"""Tests related to preference aggregation of reference points and max-min fairness."""

import numpy as np
import pytest

from desdeo.gdm.grp_subproblem import (
    MIN_CIP_DISTANCE,
    additive_preference_constraints,
    build_grp_subproblem,
    evaluate_additive_scores,
    evaluate_symmetric_cones_scores,
    maxmin_fairness_constraints,
    maxmin_fairness_objective,
    solve_grp_subproblem,
    symmetric_cones_preference_constraints,
)
from desdeo.problem import get_ideal_dict, get_nadir_dict, objective_dict_to_numpy_array
from desdeo.problem.testproblems import binh_and_korn, river_pollution_problem, zdt1
from desdeo.tools.pyomo_solver_interfaces import IpoptOptions
from desdeo.tools.utils import PyomoIpoptSolver


@pytest.fixture
def zdt1_setup():
    """Problem setup for ZDT1."""
    problem = zdt1(30)
    nadir = objective_dict_to_numpy_array(problem, get_nadir_dict(problem))
    ideal = objective_dict_to_numpy_array(problem, get_ideal_dict(problem))
    cip = np.array([1.0, 1.0])
    rps = np.array([[0.1, 0.95], [0.5, 0.83], [0.9, 0.69], [0.6, 0.75]])
    return problem, ideal, nadir, cip, rps


MODELS = {
    "additive": (additive_preference_constraints, evaluate_additive_scores),
    "cones": (symmetric_cones_preference_constraints, evaluate_symmetric_cones_scores),
}

SCORE_ATOL = 1e-3

# Setups of the group reference point paper (ZDT1, ideal = (0, 0), nadir = (1, 1)): CIP, RPs and the expected
# GRP and evaluation scores of the symmetric cones (cone_alpha = 0.5) and additive models.
PAPER_SETUPS = {
    "example_1": {
        "cip": [1.0, 1.0],
        "rps": [[0.60, 0.80], [0.66, 0.67], [0.82, 0.72], [0.80, 0.75], [0.62, 0.90]],
        "cones_grp": [0.6243, 0.7474],
        "cones_s": [0.8745, 0.7707, 0.7098, 0.9259, 0.7098],
        "additive_s": [1.0100, 1.0000, 1.3863, 1.4683, 1.0505],
    },
    "example_1_alt": {
        "cip": [1.0, 1.0],
        "rps": [[0.60, 0.80], [0.66, 0.67], [0.82, 0.72], [0.90, 0.75], [0.62, 0.90]],
        "cones_grp": [0.6380, 0.7177],
        "cones_s": [0.8038, 0.8585, 0.8451, 0.6136, 0.6136],
        "additive_s": [1.0100, 1.0000, 1.3863, 1.6069, 1.0505],
    },
    "example_2": {
        "cip": [0.5, 0.5],
        "rps": [[0.30, 0.05], [0.40, 0.15], [0.42, 0.39], [0.30, 0.30], [0.11, 0.44]],
        "cones_grp": [0.2052, 0.2447],
        "cones_s": [0.3805, 0.3109, 2.1444, 1.2767, 0.3109],
        "additive_s": [0.7932, 1.0161, 2.9943, 1.4426, 0.7932],
    },
    "scaling_original": {
        "cip": [1.0, 1.0],
        "rps": [[0.10, 0.95], [0.50, 0.83], [0.90, 0.69], [0.60, 0.75]],
        "cones_grp": [0.6077, 0.7485],
        "cones_s": [0.1955, 0.6448, 0.1955, 0.9765],
        "additive_s": [0.9953, 1.6373, 0.9953, 1.6683],
    },
}

PROJECTIONS = np.array([[0.01, 0.99], [0.1, 0.7], [0.75, 0.18], [0.22, 0.46]])


def _solve(rps, cip, ideal, nadir, model, projections=None, preference_kwargs=None):
    """Builds and solves the GRP subproblem, returns the optimal variables."""
    factory, _ = MODELS[model]
    problem = build_grp_subproblem(
        rps=rps,
        cip=cip,
        ideal=ideal,
        nadir=nadir,
        preference_factory=factory,
        fairness_constraints_factory=maxmin_fairness_constraints,
        fairness_objective_factory=maxmin_fairness_objective,
        projections=projections,
        preference_kwargs=preference_kwargs,
    )
    result = PyomoIpoptSolver(problem).solve("obj_alpha_min")
    assert result.success
    return result.optimal_variables


def _grp_and_scores(variables, n_objs, n_dms):
    grp = np.array([variables[f"cgrp_{k}"] for k in range(n_objs)])
    scores = np.array([variables[f"s_{m}"] for m in range(n_dms)])
    return grp, scores


def _random_case(seed, n_objs, n_dms):
    """Random setup in the unit hypercube: CIP in [0.5, 1]^k, RPs dominating the CIP."""
    rng = np.random.default_rng(seed)
    cip = rng.uniform(0.5, 1.0, n_objs)
    rps = rng.uniform(0.0, cip, (n_dms, n_objs))
    return rps, cip, np.zeros(n_objs), np.ones(n_objs)


@pytest.mark.gdmtools
def test_additive_model_zdt1(zdt1_setup):
    """Test the additive local preference model using IPOPT on ZDT1."""
    _problem, ideal, nadir, cip, rps = zdt1_setup
    grp_subproblem = build_grp_subproblem(
        rps=rps,
        cip=cip,
        ideal=ideal,
        nadir=nadir,
        preference_factory=additive_preference_constraints,
        fairness_constraints_factory=maxmin_fairness_constraints,
        fairness_objective_factory=maxmin_fairness_objective,
    )

    result = PyomoIpoptSolver(grp_subproblem).solve("obj_alpha_min")
    assert result is not None
    assert result.success

    cgrp_0, cgrp_1 = result.optimal_variables["cgrp_0"], result.optimal_variables["cgrp_1"]
    assert isinstance(cgrp_0, (int, float))
    assert isinstance(cgrp_1, (int, float))
    assert 0.0 <= cgrp_0 <= 1.0
    assert 0.0 <= cgrp_1 <= 1.0
    assert np.isclose(cgrp_0, 0.1, atol=1e-2)
    assert np.isclose(cgrp_1, 0.95, atol=1e-2)

    assert all(float(result.optimal_variables[f"s_{m}"]) > 0 for m in range(len(rps)))  # type: ignore

    w_sum = sum([result.optimal_variables[f"w_{m}"] for m in range(len(rps))])  # pyright: ignore
    assert np.isclose(w_sum, 1.0, atol=1e-4)


@pytest.mark.gdmtools
def test_cones_model_zdt1(zdt1_setup):
    """Test the symmetric cones model."""
    _problem, ideal, nadir, cip, rps = zdt1_setup
    grp_subproblem = build_grp_subproblem(
        rps=rps,
        cip=cip,
        ideal=ideal,
        nadir=nadir,
        preference_factory=symmetric_cones_preference_constraints,
        fairness_constraints_factory=maxmin_fairness_constraints,
        fairness_objective_factory=maxmin_fairness_objective,
    )

    result = PyomoIpoptSolver(grp_subproblem).solve("obj_alpha_min")
    assert result is not None
    assert result.success
    cgrp_0 = result.optimal_variables["cgrp_0"]
    cgrp_1 = result.optimal_variables["cgrp_1"]
    assert isinstance(cgrp_0, (int, float))
    assert isinstance(cgrp_1, (int, float))
    assert 0.0 <= cgrp_0 <= 1.0
    assert 0.0 <= cgrp_1 <= 1.0
    assert np.isclose(cgrp_0, 0.6, atol=1e-2)
    assert np.isclose(cgrp_1, 0.75, atol=1e-2)

    assert all(float(result.optimal_variables[f"s_{m}"]) > 0 for m in range(len(rps)))  # type: ignore

    w_sum = sum([result.optimal_variables[f"w_{m}"] for m in range(len(rps))])  # pyright: ignore
    assert np.isclose(w_sum, 1.0, atol=1e-4)


@pytest.mark.gdmtools
def test_scaling_projections(zdt1_setup):
    """Test that providing Pareto projections alters the resulting GRP."""
    _problem, ideal, nadir, cip, rps = zdt1_setup
    projections = np.array([[0.01, 0.99], [0.1, 0.7], [0.75, 0.18], [0.22, 0.46]])

    prob_unscaled = build_grp_subproblem(
        rps=rps,
        cip=cip,
        ideal=ideal,
        nadir=nadir,
        preference_factory=additive_preference_constraints,
        fairness_constraints_factory=maxmin_fairness_constraints,
        fairness_objective_factory=maxmin_fairness_objective,
    )
    res_unscaled = PyomoIpoptSolver(prob_unscaled).solve("obj_alpha_min")

    prob_scaled = build_grp_subproblem(
        rps=rps,
        cip=cip,
        ideal=ideal,
        nadir=nadir,
        projections=projections,
        preference_factory=additive_preference_constraints,
        fairness_constraints_factory=maxmin_fairness_constraints,
        fairness_objective_factory=maxmin_fairness_objective,
    )
    res_scaled = PyomoIpoptSolver(prob_scaled).solve("obj_alpha_min")
    assert res_unscaled.success
    assert res_scaled.success

    # GRPs must differ due to scaling shift
    assert not np.isclose(res_unscaled.optimal_variables["cgrp_0"], res_scaled.optimal_variables["cgrp_0"])
    assert not np.isclose(res_unscaled.optimal_variables["cgrp_1"], res_scaled.optimal_variables["cgrp_1"])


@pytest.mark.gdmtools
def test_binh_and_korn():
    """Test the additive model on the Binh and Korn problem."""
    problem = binh_and_korn()
    nadir = objective_dict_to_numpy_array(problem, get_nadir_dict(problem))
    ideal = objective_dict_to_numpy_array(problem, get_ideal_dict(problem))

    cip = nadir

    # 3 DMs with unscaled reference points
    rps = np.array([[50.0, 20.0], [100.0, 25.0], [30.0, 50.0]])

    grp_subproblem = build_grp_subproblem(
        rps=rps,
        cip=cip,
        ideal=ideal,
        nadir=nadir,
        preference_factory=additive_preference_constraints,
        fairness_constraints_factory=maxmin_fairness_constraints,
        fairness_objective_factory=maxmin_fairness_objective,
    )

    result = PyomoIpoptSolver(grp_subproblem).solve("obj_alpha_min")

    assert result is not None
    assert result.success
    assert "cgrp_0" in result.optimal_variables
    assert "cgrp_1" in result.optimal_variables

    # Verify the SCALED GRP coordinates are correctly normalized to [0, 1]
    cgrp_scaled_0 = result.optimal_variables["cgrp_scaled_0"]
    cgrp_scaled_1 = result.optimal_variables["cgrp_scaled_1"]
    assert -1e-4 <= cgrp_scaled_0 <= 1.0001  # type:ignore
    assert -1e-4 <= cgrp_scaled_1 <= 1.0001  # type:ignore

    # Verify the UNSCALED GRP coordinates are successfully mapped back to the objective space, should not be [0,1]
    cgrp_0 = result.optimal_variables["cgrp_0"]
    cgrp_1 = result.optimal_variables["cgrp_1"]
    assert isinstance(cgrp_0, (int, float))
    assert isinstance(cgrp_1, (int, float))

    # Bounded by ideal and nadir (accounting for minor solver tolerances)
    assert min(ideal[0], nadir[0]) - 1e-4 <= cgrp_0 <= max(ideal[0], nadir[0]) + 1e-4
    assert min(ideal[1], nadir[1]) - 1e-4 <= cgrp_1 <= max(ideal[1], nadir[1]) + 1e-4


@pytest.mark.gdmtools
@pytest.mark.parametrize("setup_name", list(PAPER_SETUPS))
def test_paper_examples(setup_name):
    """The GRPs and evaluation scores of the paper examples are reproduced."""
    setup = PAPER_SETUPS[setup_name]
    rps, cip = np.array(setup["rps"]), np.array(setup["cip"])
    ideal, nadir = np.zeros(2), np.ones(2)

    cones_vars = _solve(rps, cip, ideal, nadir, "cones")
    grp, scores = _grp_and_scores(cones_vars, 2, len(rps))
    assert np.allclose(grp, setup["cones_grp"], atol=SCORE_ATOL)
    assert np.allclose(scores, setup["cones_s"], atol=SCORE_ATOL)

    additive_vars = _solve(rps, cip, ideal, nadir, "additive")
    _, scores = _grp_and_scores(additive_vars, 2, len(rps))
    assert np.allclose(scores, setup["additive_s"], atol=SCORE_ATOL)


def _solver_vs_evaluator_cases():
    cases = [
        (f"paper_{name}", np.array(s["rps"]), np.array(s["cip"]), np.zeros(2), np.ones(2), None)
        for name, s in PAPER_SETUPS.items()
    ]
    projected_rps = np.array([[0.1, 0.95], [0.5, 0.83], [0.9, 0.69], [0.6, 0.75]])
    cases.append(("projections", projected_rps, np.ones(2), np.zeros(2), np.ones(2), PROJECTIONS))
    for n_objs, n_dms in [(3, 4), (5, 6)]:
        cases.append((f"random_k{n_objs}_m{n_dms}", *_random_case(n_objs * 100 + n_dms, n_objs, n_dms), None))
    return cases


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
@pytest.mark.parametrize(
    ("rps", "cip", "ideal", "nadir", "projections"),
    [c[1:] for c in _solver_vs_evaluator_cases()],
    ids=[c[0] for c in _solver_vs_evaluator_cases()],
)
def test_solver_scores_match_exact_evaluation(model, rps, cip, ideal, nadir, projections):
    """The scores reported by the solver are the exact scores of the returned GRP for all decision makers."""
    _, evaluate = MODELS[model]
    variables = _solve(rps, cip, ideal, nadir, model, projections)
    grp, scores = _grp_and_scores(variables, len(cip), len(rps))

    exact = evaluate(grp, rps, cip, ideal, nadir, projections)
    assert np.allclose(scores, exact, atol=SCORE_ATOL)

    # max-min value is the worst score, and the GRP is a convex combination of the RPs
    assert np.isclose(variables["alpha"], exact.min(), atol=SCORE_ATOL)
    weights = np.array([variables[f"w_{m}"] for m in range(len(rps))])
    assert np.all(weights >= -1e-6)
    assert np.isclose(weights.sum(), 1.0, atol=1e-6)
    assert np.allclose(grp, weights @ rps, atol=1e-5)


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
def test_scaling_matches_prescaled_problem(model):
    """Solving with arbitrary ideal and nadir gives the same GRP as the pre-scaled problem, mapped back."""
    rps_unit, cip_unit, ideal_unit, nadir_unit = _random_case(7, 2, 4)
    ideal, nadir = np.array([-5.0, 100.0]), np.array([15.0, 400.0])
    to_original = lambda x: ideal + x * (nadir - ideal)  # noqa: E731

    unit_vars = _solve(rps_unit, cip_unit, ideal_unit, nadir_unit, model)
    orig_vars = _solve(to_original(rps_unit), to_original(cip_unit), ideal, nadir, model)

    grp_unit, scores_unit = _grp_and_scores(unit_vars, 2, 4)
    grp_orig, scores_orig = _grp_and_scores(orig_vars, 2, 4)
    assert np.allclose(grp_orig, to_original(grp_unit), atol=1e-3 * (nadir - ideal))
    assert np.allclose(scores_orig, scores_unit, atol=SCORE_ATOL)


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
def test_maximized_objective_is_mirrored(model):
    """Flipping the sign of an objective (with its ideal and nadir) mirrors the GRP and keeps the scores."""
    rps, cip, _, _ = _random_case(11, 2, 4)
    ideal, nadir = np.array([-5.0, 100.0]), np.array([15.0, 400.0])
    to_original = lambda x: ideal + x * (nadir - ideal)  # noqa: E731
    rps, cip = to_original(rps), to_original(cip)

    flip = np.array([1.0, -1.0])  # second objective is maximized
    base_vars = _solve(rps, cip, ideal, nadir, model)
    flip_vars = _solve(rps * flip, cip * flip, ideal * flip, nadir * flip, model)

    grp_base, scores_base = _grp_and_scores(base_vars, 2, 4)
    grp_flip, scores_flip = _grp_and_scores(flip_vars, 2, 4)
    assert np.allclose(grp_flip, grp_base * flip, atol=1e-3 * (nadir - ideal))
    assert np.allclose(scores_flip, scores_base, atol=SCORE_ATOL)


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
def test_identical_reference_points(model):
    """If all DMs agree, the GRP is their common reference point and every evaluation score is one."""
    rps, cip = np.array([[0.6, 0.7]] * 4), np.array([1.0, 1.0])
    variables = _solve(rps, cip, np.zeros(2), np.ones(2), model)
    grp, scores = _grp_and_scores(variables, 2, 4)
    assert np.allclose(grp, [0.6, 0.7], atol=SCORE_ATOL)
    assert np.allclose(scores, 1.0, atol=SCORE_ATOL)


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
@pytest.mark.parametrize(
    "rps",
    [
        np.array([[0.9, 0.8], [0.7, 0.4], [0.8, 0.6]]),  # collinear with the CIP
        np.array([[0.10, 0.95], [0.50, 0.83], [0.40, 0.81]]),  # GRP ends up on a DM's own line
    ],
    ids=["collinear", "grp_on_dm_line"],
)
def test_degenerate_geometries(model, rps):
    """Degenerate geometries are solved, with scores matching the exact evaluation."""
    _, evaluate = MODELS[model]
    cip, ideal, nadir = np.ones(2), np.zeros(2), np.ones(2)
    variables = _solve(rps, cip, ideal, nadir, model)
    grp, scores = _grp_and_scores(variables, 2, len(rps))
    assert np.allclose(scores, evaluate(grp, rps, cip, ideal, nadir), atol=SCORE_ATOL)


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
@pytest.mark.parametrize("distance", [0.1, 0.01, 1e-3])
def test_reference_points_close_to_cip(model, distance):
    """The max-min value depends on the directions of the reference points, but not on their distance from the CIP.

    IPOPT fails for the draws 35, 48 and 81 at some distances, if the norm constraint of the cones model is not divided
    by the squared distance of the reference point from the CIP.
    """
    _, evaluate = MODELS[model]
    cip, ideal, nadir = np.ones(2), np.zeros(2), np.ones(2)
    for seed in (0, 1, 2, 3, 35, 48, 81):
        improvements = np.random.default_rng(seed).uniform(0.05, 1.0, (4, 2))
        far_vars = _solve(cip - improvements, cip, ideal, nadir, model)

        rps = cip - distance * improvements
        variables = _solve(rps, cip, ideal, nadir, model)
        grp, scores = _grp_and_scores(variables, 2, 4)
        assert np.allclose(scores, evaluate(grp, rps, cip, ideal, nadir), atol=SCORE_ATOL)
        assert np.isclose(scores.min(), far_vars["alpha"], atol=SCORE_ATOL)


@pytest.mark.gdmtools
def test_cone_alpha_via_preference_kwargs():
    """`cone_alpha` can be set through `preference_kwargs`, and it is validated."""
    setup = PAPER_SETUPS["scaling_original"]
    rps, cip = np.array(setup["rps"]), np.array(setup["cip"])
    ideal, nadir = np.zeros(2), np.ones(2)

    default_vars = _solve(rps, cip, ideal, nadir, "cones")
    explicit_vars = _solve(rps, cip, ideal, nadir, "cones", preference_kwargs={"cone_alpha": 0.5})
    assert np.allclose(_grp_and_scores(default_vars, 2, 4)[0], _grp_and_scores(explicit_vars, 2, 4)[0], atol=1e-6)

    # the solver respects the given width: scores match the evaluator with the same cone_alpha
    for cone_alpha in (0.2, 0.8):
        variables = _solve(rps, cip, ideal, nadir, "cones", preference_kwargs={"cone_alpha": cone_alpha})
        grp, scores = _grp_and_scores(variables, 2, 4)
        exact = evaluate_symmetric_cones_scores(grp, rps, cip, ideal, nadir, cone_alpha=cone_alpha)
        assert np.allclose(scores, exact, atol=SCORE_ATOL)

    # a larger cone_alpha means a narrower cone, which penalizes lateral deviation more: lower scores off the lines
    point = np.array([0.5, 0.9])
    narrow, wide = (evaluate_symmetric_cones_scores(point, rps, cip, ideal, nadir, cone_alpha=a) for a in (0.8, 0.2))
    assert np.all(narrow <= wide + 1e-12)

    for bad_alpha in (0.0, 1.0, -0.1, 1.5):
        with pytest.raises(ValueError, match="cone_alpha"):
            build_grp_subproblem(
                rps=rps,
                cip=cip,
                ideal=ideal,
                nadir=nadir,
                preference_factory=symmetric_cones_preference_constraints,
                fairness_constraints_factory=maxmin_fairness_constraints,
                fairness_objective_factory=maxmin_fairness_objective,
                preference_kwargs={"cone_alpha": bad_alpha},
            )


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
def test_solve_grp_subproblem(model):
    """The helper returns the same GRP as the manual build and solve, with exact scores."""
    _, evaluate = MODELS[model]
    rps, cip, _, _ = _random_case(5, 3, 4)
    ideal, nadir = np.array([-5.0, 100.0, 0.0]), np.array([15.0, 400.0, 2.0])
    to_original = lambda x: ideal + x * (nadir - ideal)  # noqa: E731
    rps, cip = to_original(rps), to_original(cip)

    result = solve_grp_subproblem(rps, cip, ideal, nadir, preference_model=model)
    manual_grp, _ = _grp_and_scores(_solve(rps, cip, ideal, nadir, model), 3, 4)

    assert result.success
    assert result.grp.shape == (3,)
    assert result.evaluation_scores.shape == (4,)
    assert result.weights.shape == (4,)
    assert np.allclose(result.grp, manual_grp, atol=1e-4 * (nadir - ideal))
    assert np.allclose(result.evaluation_scores, evaluate(result.grp, rps, cip, ideal, nadir), atol=1e-12)
    assert np.isclose(result.alpha, result.evaluation_scores.min())
    assert np.isclose(result.weights.sum(), 1.0, atol=1e-6)
    assert np.allclose(result.grp, result.weights @ rps, atol=1e-4 * (nadir - ideal))


@pytest.mark.gdmtools
def test_solve_grp_subproblem_options_and_errors():
    """`preference_kwargs` reach the model, and unknown models are rejected."""
    rps, cip, ideal, nadir = _random_case(5, 2, 4)

    result = solve_grp_subproblem(rps, cip, ideal, nadir, "cones", preference_kwargs={"cone_alpha": 0.2})
    assert result.success
    exact = evaluate_symmetric_cones_scores(result.grp, rps, cip, ideal, nadir, cone_alpha=0.2)
    assert np.allclose(result.evaluation_scores, exact)

    with pytest.raises(ValueError, match="Unknown preference model"):
        solve_grp_subproblem(rps, cip, ideal, nadir, "median")  # type: ignore[arg-type]


@pytest.mark.gdmtools
@pytest.mark.parametrize(
    ("model", "expected_grp", "expected_s"),
    [
        ("additive", [0.6, 0.75], [0.4139, 0.4802, 0.4031, 0.5202]),
        ("cones", [0.6546, 0.7391], [0.1182, 0.2878, 0.1182, 0.4334]),
    ],
)
def test_solve_grp_subproblem_with_projections(model, expected_grp, expected_s):
    """The scores are scaled with the projections, while the GRP stays in the convex hull of the reference points.

    Projected scaling example of the paper: the reference points of "scaling_original" projected onto the Pareto
    front of ZDT1 along the improvement directions of the decision makers.
    """
    setup = PAPER_SETUPS["scaling_original"]
    rps, cip = np.array(setup["rps"]), np.array(setup["cip"])
    projections = np.array([[0.003068, 0.944615], [0.094735, 0.692210], [0.725280, 0.148367], [0.231000, 0.519375]])

    result = solve_grp_subproblem(rps, cip, np.zeros(2), np.ones(2), model, projections=projections)

    assert result.success
    assert np.allclose(result.grp, expected_grp, atol=SCORE_ATOL)
    assert np.allclose(result.evaluation_scores, expected_s, atol=SCORE_ATOL)
    assert np.allclose(result.grp, result.weights @ rps, atol=1e-5)


class _FailingSolver:
    """A solver that raises an error when solving."""

    def __init__(self, problem):
        self.problem = problem

    def solve(self, target):
        msg = f"could not solve {target}"
        raise RuntimeError(msg)


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
@pytest.mark.parametrize(
    ("solver_kwargs", "message"),
    [
        ({"solver_options": IpoptOptions(max_iter=1)}, "maxIterations"),  # stops before the optimum
        ({"solver": _FailingSolver}, "could not solve"),  # raises an error
    ],
    ids=["not_converged", "raises"],
)
def test_solve_grp_subproblem_failure(model, solver_kwargs, message):
    """A failed solve is reported as a failure, and no unfinished GRP is returned."""
    rps, cip, ideal, nadir = _random_case(5, 2, 4)
    result = solve_grp_subproblem(rps, cip, ideal, nadir, model, **solver_kwargs)

    assert not result.success
    assert message in result.message
    assert result.grp is None
    assert result.evaluation_scores is None
    assert result.alpha is None
    assert result.weights is None


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
@pytest.mark.parametrize("at_cip", ["reference_point", "projection"])
def test_reference_point_at_cip_is_rejected(model, at_cip):
    """A decision maker without a direction of improvement is reported, instead of dividing by zero."""
    _, evaluate = MODELS[model]
    ideal, nadir = np.array([-5.0, 100.0]), np.array([15.0, 400.0])
    cip = np.array([10.0, 300.0])
    rps = np.array([[0.0, 200.0], [5.0, 150.0], [2.0, 250.0]])
    projections = None
    if at_cip == "reference_point":
        rps[1] = cip
    else:
        projections = rps - 1.0
        projections[1] = cip

    with pytest.raises(ValueError, match=r"indices \[1\]"):
        solve_grp_subproblem(rps, cip, ideal, nadir, model, projections=projections)
    with pytest.raises(ValueError, match=r"indices \[1\]"):
        evaluate(rps[0], rps, cip, ideal, nadir, projections)


@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
@pytest.mark.parametrize("too_close", ["reference_point", "projection"])
def test_solve_grp_subproblem_minimum_distance(model, too_close):
    """Reference points and projections closer than the minimum distance to the CIP are rejected, others are not."""
    ideal, nadir = np.array([-5.0, 100.0]), np.array([15.0, 400.0])
    cip = np.array([10.0, 300.0])
    rps = np.array([[0.0, 200.0], [5.0, 150.0], [2.0, 250.0]])
    projections = rps - 1.0
    points = rps if too_close == "reference_point" else projections
    direction = np.array([0.6, 0.8]) * (nadir - ideal)  # of unit length in the scaled space

    points[1] = cip - 0.99 * MIN_CIP_DISTANCE * direction
    with pytest.raises(ValueError, match=r"at least 0.02 away .* indices \[1\]"):
        solve_grp_subproblem(rps, cip, ideal, nadir, model, projections=projections)

    points[1] = cip - MIN_CIP_DISTANCE * direction
    assert solve_grp_subproblem(rps, cip, ideal, nadir, model, projections=projections).success


@pytest.mark.slow
@pytest.mark.gdmtools
@pytest.mark.parametrize("model", list(MODELS))
def test_many_objectives_and_dms(model):
    """Five objectives and ten decision makers."""
    _, evaluate = MODELS[model]
    rps, cip, ideal, nadir = _random_case(2024, 5, 10)
    variables = _solve(rps, cip, ideal, nadir, model)
    grp, scores = _grp_and_scores(variables, 5, 10)
    assert np.allclose(scores, evaluate(grp, rps, cip, ideal, nadir), atol=SCORE_ATOL)


@pytest.mark.slow
@pytest.mark.gdmtools
def test_river_pollution_many_objective():
    """Test the symmetric cones on the River Pollution problem."""
    problem = river_pollution_problem()
    nadir = objective_dict_to_numpy_array(problem, get_nadir_dict(problem))
    ideal = objective_dict_to_numpy_array(problem, get_ideal_dict(problem))

    cip = nadir
    num_objs = len(problem.objectives)

    # Create 3 DMs with reference points distributed between the Ideal and Nadir points with DM3 being most greedy
    rps = np.array(
        [
            ideal * 0.2 + nadir * 0.8,
            ideal * 0.5 + nadir * 0.5,
            ideal * 0.8 + nadir * 0.2,
        ]
    )

    grp_subproblem = build_grp_subproblem(
        rps=rps,
        cip=cip,
        ideal=ideal,
        nadir=nadir,
        preference_factory=symmetric_cones_preference_constraints,
        fairness_constraints_factory=maxmin_fairness_constraints,
        fairness_objective_factory=maxmin_fairness_objective,
    )

    result = PyomoIpoptSolver(grp_subproblem).solve("obj_alpha_min")
    assert result is not None
    assert result.success

    # Check that the GRP constraints and conversions were created for all 5 objectives
    for k in range(num_objs):
        assert f"cgrp_{k}" in result.optimal_variables
        assert f"cgrp_scaled_{k}" in result.optimal_variables

        cgrp_k = result.optimal_variables[f"cgrp_{k}"]
        cgrp_scaled_k = result.optimal_variables[f"cgrp_scaled_{k}"]

        # Ensure normalization logic successfully constrained the internal solver space to [0, 1]
        assert -1e-4 <= cgrp_scaled_k <= 1.0001  # type:ignore

        # Ensure the unscaled variables successfully mapped back into the River Pollution bounds
        assert min(ideal[k], nadir[k]) - 1e-4 <= cgrp_k <= max(ideal[k], nadir[k]) + 1e-4

    # Check that all DMs received an evaluation score > 0
    assert all(float(result.optimal_variables[f"s_{m}"]) > 0 for m in range(len(rps)))  # type: ignore
