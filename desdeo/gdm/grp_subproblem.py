"""Module containing subproblem formulation for Group Reference Point (GRP) preference aggregation.

Provides models for additive and symmetric cones preference evaluations,
as well as Max-Min fairness constraints.
"""

from collections.abc import Callable
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from desdeo.problem.schema import (
    Constraint,
    ConstraintTypeEnum,
    Objective,
    ObjectiveTypeEnum,
    Problem,
    Variable,
    VariableTypeEnum,
)
from desdeo.tools.generics import BaseSolver
from desdeo.tools.pyomo_solver_interfaces import PyomoIpoptSolver

PreferenceFactory = Callable[..., tuple[list[Variable], list[Constraint]]]
"""Creates the auxiliary variables and constraints of a local preference model from scaled inputs."""
FairnessConstraintsFactory = Callable[[int], list[Constraint]]
"""Creates the constraints of the fairness operator for a given number of decision makers."""
FairnessObjectiveFactory = Callable[[], list[Objective]]
"""Creates the objective of the fairness operator."""

GRP_BOUND_PADDING = 1e-6
"""Padding of the bounds of the scaled GRP, to keep the bounds apart if all reference points agree on an objective."""

BOUND_MARGIN = 2.0
"""Safety factor of the bounds derived for the auxiliary variables of the symmetric cones model."""

NORM_SMOOTHING_EPS = 1e-8
"""Relative smoothing of the squared norm of the deviation vector in the symmetric cones model.

The constraint `norm_v**2 = ||v||**2` has a vanishing gradient where `norm_v = v = 0`, i.e., when the candidate GRP lies
exactly on a decision maker's direction. Gradient based solvers like IPOPT can stall there and report an optimal
solution that is not. For decision maker `m`, `NORM_SMOOTHING_EPS * ||d_m||**2` is added to the squared norm, which
keeps `norm_v_m >= sqrt(NORM_SMOOTHING_EPS) * ||d_m||`. Scaling with the squared distance `||d_m||` of the reference
point from the CIP keeps the bias of the score `s_m` at most `cone_ratio * sqrt(NORM_SMOOTHING_EPS)` (1e-4 for the
default cone) however close the reference point is to the CIP; an absolute smoothing would bias the score by
`1e-4 / ||d_m||`.
"""

MIN_DIRECTION_NORM = 1e-8
"""Reference points (or projections) closer than this to the CIP in the scaled space are treated as being at the CIP."""


MIN_CIP_DISTANCE = 0.02
"""The minimum distance of the reference points and their projections from the CIP in `solve_grp_subproblem`.

A Euclidean distance in the scaled space. The solver can return a wrong GRP for the symmetric cones model without
reporting a failure if a reference point is extremely close to the CIP (observed at 3e-4 and closer), and the smoothing
of the norm starts to affect the GRP if a reference point is much closer to the CIP than its projection is.
"""


def _check_directions(directions: np.ndarray, min_norm: float = MIN_DIRECTION_NORM) -> None:
    """Raises a `ValueError` if the scaled direction of improvement of a decision maker is shorter than `min_norm`."""
    # the small relative tolerance is for reference points placed exactly at the minimum distance
    too_close = np.flatnonzero(np.linalg.norm(directions, axis=1) < min_norm * (1.0 - 1e-6))
    if too_close.size > 0:
        msg = (
            f"The reference points and their projections must be at least {min_norm} away from the current iteration "
            "point in the objective space scaled to [0, 1], but they are not for the decision makers with indices "
            f"{too_close.tolist()}."
        )
        raise ValueError(msg)


def _scaled_directions(
    grp: np.ndarray,
    rps: np.ndarray,
    cip: np.ndarray,
    ideal: np.ndarray,
    nadir: np.ndarray,
    projections: np.ndarray | None,
) -> tuple[np.ndarray, np.ndarray]:
    """Scales the inputs like `build_grp_subproblem` does and returns `(g - c, d_m)`."""
    ranges = nadir - ideal
    cip_scaled = (cip - ideal) / ranges
    grp_scaled = (np.asarray(grp, dtype=float) - ideal) / ranges
    scale_points = projections if projections is not None else rps
    directions = (scale_points - ideal) / ranges - cip_scaled
    _check_directions(directions)
    return grp_scaled - cip_scaled, directions


def evaluate_additive_scores(
    grp: np.ndarray,
    rps: np.ndarray,
    cip: np.ndarray,
    ideal: np.ndarray,
    nadir: np.ndarray,
    projections: np.ndarray | None = None,
) -> np.ndarray:
    """Computes the additive evaluation score `s_m` of each decision maker at a candidate GRP.

    Pure numpy evaluation of `s_m = d_m . (g - c) / ||d_m||^2` in the objective space scaled to [0, 1]
    (with `d_m` the direction from the CIP `c` to the reference point or its projection), i.e., the same
    quantity the constraints of `additive_preference_constraints` define. Useful for scoring any candidate point
    and as an exact reference for the solver-reported scores.

    Args:
        grp (np.ndarray): The candidate group reference point, shape (k_objs,).
        rps (np.ndarray): The individual reference points, shape (m_dms, k_objs).
        cip (np.ndarray): The current iteration point.
        ideal (np.ndarray): The ideal point of the problem.
        nadir (np.ndarray): The nadir point of the problem.
        projections (np.ndarray | None, optional): Pareto optimal projections of the reference points.
            If given, they define the directions instead of `rps`. Defaults to None.

    Returns:
        np.ndarray: The scores of the decision makers, shape (m_dms,).
    """
    g_rel, d = _scaled_directions(grp, rps, cip, ideal, nadir, projections)
    return (d @ g_rel) / np.sum(d**2, axis=1)


def evaluate_symmetric_cones_scores(
    grp: np.ndarray,
    rps: np.ndarray,
    cip: np.ndarray,
    ideal: np.ndarray,
    nadir: np.ndarray,
    projections: np.ndarray | None = None,
    cone_alpha: float = 0.5,
) -> np.ndarray:
    """Computes the symmetric cones evaluation score `s_m` of each decision maker at a candidate GRP.

    Pure numpy evaluation of `s_m = P_m - beta * ||v_m|| / ||d_m||` in the objective space scaled to [0, 1],
    where `P_m = d_m . (g - c) / ||d_m||^2` is the forward progress along the decision maker's direction `d_m`,
    `v_m` is the part of `g - c` orthogonal to `d_m`, and `beta = cone_alpha / (1 - cone_alpha)`.

    Args:
        grp (np.ndarray): The candidate group reference point, shape (k_objs,).
        rps (np.ndarray): The individual reference points, shape (m_dms, k_objs).
        cip (np.ndarray): The current iteration point.
        ideal (np.ndarray): The ideal point of the problem.
        nadir (np.ndarray): The nadir point of the problem.
        projections (np.ndarray | None, optional): Pareto optimal projections of the reference points.
            If given, they define the directions instead of `rps`. Defaults to None.
        cone_alpha (float, optional): The cone width parameter, `0 < cone_alpha < 1`. Defaults to 0.5.

    Returns:
        np.ndarray: The scores of the decision makers, shape (m_dms,).
    """
    g_rel, d = _scaled_directions(grp, rps, cip, ideal, nadir, projections)
    d_norm_sq = np.sum(d**2, axis=1)
    progress = (d @ g_rel) / d_norm_sq
    deviation = g_rel[None, :] - progress[:, None] * d
    cone_ratio = cone_alpha / (1.0 - cone_alpha)
    return progress - cone_ratio * np.linalg.norm(deviation, axis=1) / np.sqrt(d_norm_sq)


def _max_distance(rps: np.ndarray, scale_points: np.ndarray, cip: np.ndarray) -> float:
    """Largest distance from the CIP to a reference point or its projection.

    Since the GRP is a convex combination of the reference points, it is at most this far from the CIP.
    """
    return float(max(np.linalg.norm(rps - cip, axis=1).max(), np.linalg.norm(scale_points - cip, axis=1).max()))


def additive_preference_constraints(
    rps: np.ndarray, cip: np.ndarray, projections: np.ndarray | None = None
) -> tuple[list[Variable], list[Constraint]]:
    """Generates DESDEO constraints for the additive local preference model.

    Formulates the evaluation score `s_m` for each decision maker by assuming
    indifference curves that are strictly orthogonal to their preferred direction of improvement.
    If `projections` are provided, they are used to define the directions instead of the
    original reference points. The score is not capped: a point that improves further than
    the reference point gets a score above one (better is better).
    The inputs are expected to be already scaled to [0, 1], as done by `build_grp_subproblem`.

    Args:
        rps (np.ndarray): An array of shape (m_dms, k_objs) containing the individual
            reference points of the decision makers. Must dominate `cip`.
        cip (np.ndarray): The current iteration point in the objective space.
        projections (np.ndarray | None, optional): An array of shape (m_dms, k_objs)
            containing the Pareto optimal projections of the reference points. Defaults to None.

    Returns:
        tuple[list[Variable], list[Constraint]]: A tuple containing an empty list of auxiliary
            variables (for interface consistency) and a list of DESDEO `Constraint` objects
            representing the additive preference evaluations.
    """
    m_dms, k_objs = rps.shape
    scale_points = projections if projections is not None else rps
    constraints = []

    for m in range(m_dms):
        denom = np.sum((scale_points[m, :] - cip) ** 2)

        terms = []
        for k in range(k_objs):
            coeff = (scale_points[m, k] - cip[k]) / denom
            terms.append(f"({coeff} * (cgrp_scaled_{k} - {cip[k]}))")

        s_expr = " + ".join(terms)
        constraints.append(
            Constraint(
                name=f"Additive_pref_DM_{m}",
                symbol=f"c_pref_{m}",
                cons_type=ConstraintTypeEnum.EQ,
                func=f"s_{m} - ({s_expr})",
                is_linear=True,
                is_twice_differentiable=True,
            )
        )

    return [], constraints


def symmetric_cones_preference_constraints(
    rps: np.ndarray, cip: np.ndarray, projections: np.ndarray | None = None, cone_alpha: float = 0.5
) -> tuple[list[Variable], list[Constraint]]:
    """Generates auxiliary variables and constraints for the symmetric cones preference model.

    The score of a decision maker is the forward progress of the candidate point along the
    decision maker's preferred direction `d_m` minus a penalty for deviating laterally from it:
    `s_m = P_m - cone_ratio * ||v_m|| / ||d_m||`, where `cone_ratio = cone_alpha / (1 - cone_alpha)`.
    This gives symmetric, V-shaped indifference curves (a cone) with half-angle `phi`,
    `tan(phi) = (1 - cone_alpha) / cone_alpha`: `cone_alpha = 0.5` is a 45 degree cone, and a larger
    `cone_alpha` gives a narrower, stricter cone.
    The norm of the deviation is smoothed relative to the distance of the reference point from the CIP
    (see `NORM_SMOOTHING_EPS`) to keep the non-linear constraints numerically stable for
    gradient-based solvers (like IPOPT).
    The inputs are expected to be already scaled to [0, 1], as done by `build_grp_subproblem`.

    Args:
        rps (np.ndarray): An array of shape (m_dms, k_objs) containing the individual
            reference points of the decision makers. Must dominate `cip`.
        cip (np.ndarray): The current iteration point in the objective space.
        projections (np.ndarray | None, optional): An array of shape (m_dms, k_objs)
            containing the Pareto optimal projections of the reference points for scaling.
            Defaults to None.
        cone_alpha (float, optional): A parameter controlling the width (angle) of the
            symmetric preference cone, `0 < cone_alpha < 1`. Defaults to 0.5.

    Raises:
        ValueError: If `cone_alpha` is not strictly between 0 and 1.

    Returns:
        tuple[list[Variable], list[Constraint]]: A tuple containing a list of auxiliary
            DESDEO `Variable` objects and a list of DESDEO `Constraint` objects formulating
            the non-linear geometric cone model.
    """
    if not 0.0 < cone_alpha < 1.0:
        msg = f"cone_alpha must be strictly between 0 and 1, got {cone_alpha}."
        raise ValueError(msg)

    m_dms, k_objs = rps.shape
    scale_points = projections if projections is not None else rps

    aux_variables = []
    constraints = []
    cone_ratio = cone_alpha / (1.0 - cone_alpha)
    max_dist = _max_distance(rps, scale_points, cip)
    bound = BOUND_MARGIN * max_dist
    initial_direction = np.mean(rps, axis=0) - cip  # the initial value of the GRP is the mean of the RPs

    for m in range(m_dms):
        d_m = scale_points[m, :] - cip
        d_m_norm_sq = np.sum(d_m**2)
        d_m_norm = np.sqrt(d_m_norm_sq)
        d_m_hat = d_m / d_m_norm
        eps_m = NORM_SMOOTHING_EPS * d_m_norm_sq

        # Initial values of the auxiliary variables, consistent with the initial value of the GRP
        initial_t = initial_direction @ d_m / d_m_norm_sq
        initial_b = cip + initial_t * d_m
        initial_v = initial_direction - initial_t * d_m
        initial_norm_v = np.sqrt(initial_v @ initial_v + eps_m)
        initial_x = initial_b - initial_norm_v * cone_ratio * d_m_hat

        # --- 1. Auxiliary Variables ---
        # The bounds follow from the GRP being at most max_dist away from the CIP, with a safety margin.
        t_bound = BOUND_MARGIN * max_dist / d_m_norm
        aux_variables.append(
            Variable(
                name=f"t_DM_{m}",
                symbol=f"t_{m}",
                variable_type=VariableTypeEnum.real,
                lowerbound=-t_bound,
                upperbound=t_bound,
                initial_value=initial_t,
            )
        )
        aux_variables.append(
            Variable(
                name=f"norm_v_DM_{m}",
                symbol=f"norm_v_{m}",
                variable_type=VariableTypeEnum.real,
                lowerbound=0.0,
                upperbound=bound,
                initial_value=initial_norm_v,
            )
        )

        for k in range(k_objs):
            aux_variables.append(
                Variable(
                    name=f"b_{m}_{k}",
                    symbol=f"b_{m}_{k}",
                    variable_type=VariableTypeEnum.real,
                    lowerbound=cip[k] - bound,
                    upperbound=cip[k] + bound,
                    initial_value=initial_b[k],
                )
            )
            aux_variables.append(
                Variable(
                    name=f"v_{m}_{k}",
                    symbol=f"v_{m}_{k}",
                    variable_type=VariableTypeEnum.real,
                    lowerbound=-bound,
                    upperbound=bound,
                    initial_value=initial_v[k],
                )
            )
            aux_variables.append(
                Variable(
                    name=f"x_{m}_{k}",
                    symbol=f"x_{m}_{k}",
                    variable_type=VariableTypeEnum.real,
                    lowerbound=cip[k] - bound * (1.0 + cone_ratio),
                    upperbound=cip[k] + bound * (1.0 + cone_ratio),
                    initial_value=initial_x[k],
                )
            )

        # --- 2. Geometric Constraints ---
        # 2a. b_m lies on direction vector
        for k in range(k_objs):
            constraints.append(
                Constraint(
                    name=f"Line_Eq_b_{m}_{k}",
                    symbol=f"c_b_{m}_{k}",
                    cons_type=ConstraintTypeEnum.EQ,
                    func=f"b_{m}_{k} - ({cip[k]} + t_{m} * {d_m[k]})",
                    is_linear=True,
                    is_twice_differentiable=True,
                )
            )

        # 2b. Orthogonality
        ortho_terms = " + ".join([f"({d_m[k]} * (cgrp_scaled_{k} - b_{m}_{k}))" for k in range(k_objs)])
        constraints.append(
            Constraint(
                name=f"Orthogonality_{m}",
                symbol=f"c_ortho_{m}",
                cons_type=ConstraintTypeEnum.EQ,
                func=ortho_terms,
                is_linear=True,
                is_twice_differentiable=True,
            )
        )

        # 2c. Deviation vector v_m
        for k in range(k_objs):
            constraints.append(
                Constraint(
                    name=f"Dev_Vec_{m}_{k}",
                    symbol=f"c_v_{m}_{k}",
                    cons_type=ConstraintTypeEnum.EQ,
                    func=f"v_{m}_{k} - (cgrp_scaled_{k} - b_{m}_{k})",
                    is_linear=True,
                    is_twice_differentiable=True,
                )
            )

        # 2d. Magnitude of v_m (non-linear quadratic equality, smoothed relative to ||d_m||^2).
        # Must be an equality: as an inequality the solver leaves norm_v_m too large for the decision makers that
        # do not determine the max-min value, which makes their reported scores s_m wrong.
        # Divided by ||d_m||^2, since otherwise the terms can be smaller than the tolerance of the solver when the
        # reference point is close to the CIP.
        v_sq_terms = " + ".join([f"v_{m}_{k}**2" for k in range(k_objs)])
        constraints.append(
            Constraint(
                name=f"Norm_v_{m}",
                symbol=f"c_normv_{m}",
                cons_type=ConstraintTypeEnum.EQ,
                func=f"(norm_v_{m}**2 - ({v_sq_terms})) / {d_m_norm_sq} - {NORM_SMOOTHING_EPS}",
                is_linear=False,
                is_twice_differentiable=True,
            )
        )

        # 2e. Equivalent point x_m
        for k in range(k_objs):
            constraints.append(
                Constraint(
                    name=f"Eq_Point_{m}_{k}",
                    symbol=f"c_x_{m}_{k}",
                    cons_type=ConstraintTypeEnum.EQ,
                    func=f"x_{m}_{k} - (b_{m}_{k} - norm_v_{m} * {cone_ratio} * {d_m_hat[k]})",
                    is_linear=True,
                    is_twice_differentiable=True,
                )
            )

        # 2f. Final score s_m (Dot product normalized across all k dimensions)
        s_terms = " + ".join([f"({d_m[k]} * (x_{m}_{k} - {cip[k]}))" for k in range(k_objs)])
        constraints.append(
            Constraint(
                name=f"Cone_Eval_{m}",
                symbol=f"c_pref_{m}",
                cons_type=ConstraintTypeEnum.EQ,
                func=f"s_{m} - (({s_terms}) / {d_m_norm_sq})",
                is_linear=True,
                is_twice_differentiable=True,
            )
        )

    return aux_variables, constraints


def maxmin_fairness_constraints(n_dms: int) -> list[Constraint]:
    """Generates constraints linking the fairness variable to individual evaluation scores.

    Creates linear bounds of the form `alpha <= s_m` for each decision maker. This allows
    the optimization solver to evaluate the Rawlsian fairness of a candidate group reference point.

    Args:
        n_dms (int): The total number of decision makers in the group.

    Returns:
        list[Constraint]: A list of DESDEO `Constraint` objects enforcing the max-min bounds.
    """
    constraints = []
    for m in range(n_dms):
        constraints.append(
            Constraint(
                name=f"MaxMin_Bound_DM_{m}",
                symbol=f"c_mm_{m}",
                cons_type=ConstraintTypeEnum.LTE,
                func=f"alpha - s_{m}",
                is_linear=True,
                is_twice_differentiable=True,
            )
        )
    return constraints


def maxmin_fairness_objective() -> list[Objective]:
    """Generates the objective function to maximize group fairness.

    Formulates the objective to maximize the `alpha` variable, which represents the
    evaluation score of the worst-off decision maker, achieving a max-min equilibrium.

    Note:
        Because this is defined with `maximize=True`, DESDEO's `PyomoIpoptSolver`
        (which strictly minimizes) will automatically generate a mathematically flipped
        version of this objective. **When calling the solver, you MUST append the `_min`
        suffix to the objective name**, like so: `solver.solve("obj_alpha_min")`.
        Calling `solver.solve("obj_alpha")` will incorrectly minimize the fairness.

    Returns:
        list[Objective]: A list containing a single DESDEO `Objective` set to maximize.
    """
    return [
        Objective(
            name="Maximize_Minimum_Evaluation_Score",
            symbol="obj_alpha",
            func="alpha",
            maximize=True,
            objective_type=ObjectiveTypeEnum.analytical,
            is_linear=True,
            is_twice_differentiable=True,
        )
    ]


def build_grp_subproblem(
    rps: np.ndarray,
    cip: np.ndarray,
    ideal: np.ndarray,
    nadir: np.ndarray,
    preference_factory: PreferenceFactory,
    fairness_constraints_factory: FairnessConstraintsFactory,
    fairness_objective_factory: FairnessObjectiveFactory,
    projections: np.ndarray | None = None,
    preference_kwargs: dict | None = None,
) -> Problem:
    """Assembles the Group Reference Point (GRP) subproblem into a solveable DESDEO Problem.

    Constructs the optimization problem required to find a fair collective direction of improvement.
    The candidate GRP is always a convex combination of the individual reference points `rps`
    (their convex hull); projections, when given, only replace the reference points when the
    preference model evaluates directions and scales the scores. The specified local preference
    and fairness models are then applied.
    All inputs are scaled to [0, 1] inside the subproblem. The reference points are assumed to dominate
    the current iteration point `cip`, and to be at a reasonable distance from it (at least about 1e-2 in
    the scaled space; the symmetric cones model gets numerically harder to solve the closer a reference point is
    to the `cip`); this is the responsibility of the caller. Only a reference point at the `cip` is rejected
    here, while `solve_grp_subproblem` requires the distance to be at least `MIN_CIP_DISTANCE`.

    Args:
        rps (np.ndarray): An array of shape (m_dms, k_objs) containing the individual reference points.
        cip (np.ndarray): The current iteration point in the objective space.
        ideal (np.ndarray): The ideal point of the multiobjective optimization problem.
        nadir (np.ndarray): The nadir point of the multiobjective optimization problem.
        preference_factory (PreferenceFactory): A function (e.g., `additive_preference_constraints`) that
            returns the auxiliary variables and constraints for the local preference model.
        fairness_constraints_factory (FairnessConstraintsFactory): A function that generates the bounding constraints
            for the fairness operator.
        fairness_objective_factory (FairnessObjectiveFactory): A function that generates the fairness objective.
        projections (np.ndarray | None, optional): An array of Pareto optimal projections corresponding
            to the reference points. Defaults to None.
        preference_kwargs (dict | None, optional): Extra keyword arguments passed on to `preference_factory`,
            e.g., `{"cone_alpha": 0.3}` for `symmetric_cones_preference_constraints`. Defaults to None.

    Raises:
        ValueError: If the reference point of a decision maker, or its projection when given, is at the `cip`.

    Returns:
        Problem: The fully assembled DESDEO `Problem` object, ready to be passed to a solver.
    """
    m_dms, k_objs = rps.shape

    # Scale all inputs to [0, 1] for solver stability
    ranges = nadir - ideal
    cip_scaled = (cip - ideal) / ranges
    rps_scaled = (rps - ideal) / ranges
    projections_scaled = (projections - ideal) / ranges if projections is not None else None
    _check_directions((projections_scaled if projections_scaled is not None else rps_scaled) - cip_scaled)

    # The GRP is a convex combination of the reference points, so it lies in their bounding box.
    grp_lower = rps_scaled.min(axis=0) - GRP_BOUND_PADDING
    grp_upper = rps_scaled.max(axis=0) + GRP_BOUND_PADDING
    unscaled_ends = np.stack([grp_lower * ranges + ideal, grp_upper * ranges + ideal])

    # The evaluation scores and alpha are defined by equalities and are left unbounded: their magnitude
    # grows as 1 / distance of the reference point from the CIP.
    variables = [
        Variable(
            name="Fairness_Alpha",
            symbol="alpha",
            variable_type=VariableTypeEnum.real,
            initial_value=0.0,
        )
    ]

    for m in range(m_dms):
        variables.append(
            Variable(
                name=f"Weight_DM_{m}",
                symbol=f"w_{m}",
                variable_type=VariableTypeEnum.real,
                lowerbound=0.0,
                upperbound=1.0,
                initial_value=1.0 / m_dms,
            )
        )
        variables.append(
            Variable(
                name=f"Evaluation_Score_DM_{m}",
                symbol=f"s_{m}",
                variable_type=VariableTypeEnum.real,
                initial_value=0.0,
            )
        )

    for k in range(k_objs):
        variables.append(
            Variable(
                name=f"GRP_Scaled_Coord_{k}",
                symbol=f"cgrp_scaled_{k}",
                variable_type=VariableTypeEnum.real,
                lowerbound=grp_lower[k],
                upperbound=grp_upper[k],
                initial_value=np.mean(rps_scaled[:, k]),
            )
        )
        variables.append(
            Variable(
                name=f"GRP_Coord_{k}",
                symbol=f"cgrp_{k}",
                variable_type=VariableTypeEnum.real,
                lowerbound=unscaled_ends[:, k].min(),
                upperbound=unscaled_ends[:, k].max(),
                initial_value=np.mean(rps[:, k]),
            )
        )

    constraints = []

    w_sum_expr = " + ".join([f"w_{m}" for m in range(m_dms)])
    constraints.append(
        Constraint(
            name="Convexity_Weights",
            symbol="c_conv",
            cons_type=ConstraintTypeEnum.EQ,
            func=f"({w_sum_expr}) - 1",
            is_linear=True,
            is_twice_differentiable=True,
        )
    )

    for k in range(k_objs):
        cgrp_scaled_expr = " + ".join([f"({rps_scaled[m, k]} * w_{m})" for m in range(m_dms)])
        constraints.append(
            Constraint(
                name=f"GRP_scaled_Definition_{k}",
                symbol=f"c_cgrp_scaled_{k}",
                cons_type=ConstraintTypeEnum.EQ,
                func=f"cgrp_scaled_{k} - ({cgrp_scaled_expr})",
                is_linear=True,
                is_twice_differentiable=True,
            )
        )
        # Bridge Constraint: Unscaled = Scaled * Range + Ideal
        constraints.append(
            Constraint(
                name=f"GRP_Unscaled_Bridge_{k}",
                symbol=f"c_bridge_{k}",
                cons_type=ConstraintTypeEnum.EQ,
                func=f"cgrp_{k} - (cgrp_scaled_{k} * {ranges[k]} + {ideal[k]})",
                is_linear=True,
                is_twice_differentiable=True,
            )
        )

    aux_vars, pref_constraints = preference_factory(
        rps_scaled, cip_scaled, projections_scaled, **(preference_kwargs or {})
    )
    variables.extend(aux_vars)
    constraints.extend(pref_constraints)
    constraints.extend(fairness_constraints_factory(m_dms))

    return Problem(
        name="Group_Reference_Point_Subproblem",
        description="Group Reference Point (GRP) preference aggregation subproblem with max-min fairness.",
        variables=variables,
        constraints=constraints,
        objectives=fairness_objective_factory(),
    )


class GRPResult(BaseModel):
    """The result of solving the GRP subproblem with `solve_grp_subproblem`.

    If the solver failed, `success` is False, `message` describes the failure, and the other fields are None.
    """

    model_config = ConfigDict(use_attribute_docstrings=True, arbitrary_types_allowed=True)

    grp: np.ndarray | None
    """The group reference point in the original objective space, shape (k_objs,)."""
    evaluation_scores: np.ndarray | None
    """The exact evaluation score `s_m` of each decision maker at `grp`, shape (m_dms,)."""
    alpha: float | None
    """The max-min value, i.e., the evaluation score of the worst-off decision maker."""
    weights: np.ndarray | None
    """The convex combination weights of the reference points that define `grp`, shape (m_dms,)."""
    success: bool
    """Whether the solver reported an optimal solution."""
    message: str
    """The message of the solver."""


PREFERENCE_MODELS: dict[str, tuple[PreferenceFactory, Callable[..., np.ndarray]]] = {
    "additive": (additive_preference_constraints, evaluate_additive_scores),
    "cones": (symmetric_cones_preference_constraints, evaluate_symmetric_cones_scores),
}
"""The available preference models: a name mapped to its constraint factory and its exact score evaluator."""


def solve_grp_subproblem(
    rps: np.ndarray,
    cip: np.ndarray,
    ideal: np.ndarray,
    nadir: np.ndarray,
    preference_model: Literal["additive", "cones"] = "additive",
    projections: np.ndarray | None = None,
    preference_kwargs: dict | None = None,
    solver: type[BaseSolver] = PyomoIpoptSolver,
    solver_options: object | None = None,
) -> GRPResult:
    """Finds the max-min fair Group Reference Point (GRP) for a group of decision makers.

    Builds the GRP subproblem with `build_grp_subproblem`, solves it, and returns the GRP in the original objective
    space together with the exact evaluation scores of the decision makers. Works for any number of objectives.

    Args:
        rps (np.ndarray): An array of shape (m_dms, k_objs) containing the individual reference points.
            They are assumed to dominate `cip`.
        cip (np.ndarray): The current iteration point in the objective space.
        ideal (np.ndarray): The ideal point of the multiobjective optimization problem.
        nadir (np.ndarray): The nadir point of the multiobjective optimization problem.
        preference_model (Literal["additive", "cones"], optional): The local preference model.
            Defaults to "additive".
        projections (np.ndarray | None, optional): Pareto optimal projections of the reference points.
            Defaults to None.
        preference_kwargs (dict | None, optional): Extra keyword arguments for the preference model,
            e.g., `{"cone_alpha": 0.3}` for "cones". Defaults to None.
        solver (type[BaseSolver], optional): The solver class used to solve the subproblem, must support
            non-linear constraints. Defaults to `PyomoIpoptSolver`.
        solver_options (object | None, optional): Options passed on to the solver. If None, the solver defaults
            are used. Defaults to None.

    Raises:
        ValueError: If `preference_model` is not one of the available models, or if the reference point of a
            decision maker, or its projection when given, is closer than `MIN_CIP_DISTANCE` to the `cip` in the
            scaled space.

    Returns:
        GRPResult: The GRP, the evaluation scores, the max-min value and the weights.
    """
    if preference_model not in PREFERENCE_MODELS:
        msg = f"Unknown preference model {preference_model!r}; expected one of {sorted(PREFERENCE_MODELS)}."
        raise ValueError(msg)
    factory, evaluate = PREFERENCE_MODELS[preference_model]

    for points in (rps, projections):
        if points is not None:
            _check_directions((points - cip) / (nadir - ideal), MIN_CIP_DISTANCE)

    m_dms, k_objs = rps.shape
    problem = build_grp_subproblem(
        rps,
        cip,
        ideal,
        nadir,
        factory,
        maxmin_fairness_constraints,
        maxmin_fairness_objective,
        projections,
        preference_kwargs,
    )

    try:
        grp_solver = solver(problem) if solver_options is None else solver(problem, solver_options)
        result = grp_solver.solve("obj_alpha_min")
    except Exception as error:
        return GRPResult(grp=None, evaluation_scores=None, alpha=None, weights=None, success=False, message=str(error))

    if not result.success:
        # The solver stopped before reaching an optimum: its last point is not a max-min fair GRP.
        return GRPResult(
            grp=None, evaluation_scores=None, alpha=None, weights=None, success=False, message=result.message
        )

    variables = result.optimal_variables
    grp_scaled = np.array([variables[f"cgrp_scaled_{k}"] for k in range(k_objs)])
    grp = grp_scaled * (nadir - ideal) + ideal
    evaluation_scores = evaluate(grp, rps, cip, ideal, nadir, projections, **(preference_kwargs or {}))

    return GRPResult(
        grp=grp,
        evaluation_scores=evaluation_scores,
        alpha=float(np.min(evaluation_scores)),
        weights=np.array([variables[f"w_{m}"] for m in range(m_dms)]),
        success=True,
        message=result.message,
    )
