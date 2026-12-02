"""Test for adding and utilizing scalarization functions."""

import numpy as np
import numpy.testing as npt
import polars as pl
import pytest

from desdeo.problem import (
    ConstraintTypeEnum,
    Objective,
    PolarsEvaluator,
    Problem,
    SimulatorEvaluator,
    SympyEvaluator,
    Variable,
    VariableTypeEnum,
)
from desdeo.problem.testproblems import (
    dtlz2,
    momip_ti7,
    river_pollution_problem,
    simple_test_problem,
)
from desdeo.tools import (
    BonminOptions,
    NevergradGenericOptions,
    NevergradGenericSolver,
    PyomoBonminSolver,
    ScipyMinimizeSolver,
    guess_best_solver,
)
from desdeo.tools.group_scalarization import (
    add_group_asf,
    add_group_asf_agg,
    add_group_asf_agg_diff,
    add_group_asf_diff,
    add_group_guess,
    add_group_guess_agg,
    add_group_guess_agg_diff,
    add_group_guess_diff,
    add_group_nimbus,
    add_group_nimbus_compromise,
    add_group_nimbus_compromise_diff,
    add_group_nimbus_diff,
    add_group_nimbus_sf,
    add_group_scenario_sf_diff,
    add_group_scenario_sf_nondiff,
    add_group_stom,
    add_group_stom_agg,
    add_group_stom_agg_diff,
    add_group_stom_diff,
)
from desdeo.tools.pyomo_solver_interfaces import PyomoIpoptSolver
from desdeo.tools.scalarization import (
    ScalarizationError,
    add_asf_diff,
    add_asf_generic_diff,
    add_asf_generic_nondiff,
    add_asf_nondiff,
    add_desirability_funcs,
    add_epsilon_constraints,
    add_guess_sf_diff,
    add_guess_sf_nondiff,
    add_nimbus_sf_diff,
    add_nimbus_sf_nondiff,
    add_stom_sf_diff,
    add_stom_sf_nondiff,
    add_weighted_sums,
)


def flatten(nested_list: list) -> list:
    """Flattens a given nested list.

    Args:
        nested_list (list): list to be flattened.

    Returns:
        list: the flattened list.
    """
    flat_list = []
    # Iterate through each element in the nested list
    for element in nested_list:
        # If the element is a list, extend the flat list with the flattened element
        if isinstance(element, list):
            flat_list.extend(flatten(element))
        else:
            # If the element is not a list, append it to the flat list
            flat_list.append(element)
    return flat_list


@pytest.fixture
def river_w_fake_ideal_and_nadir():
    """Adds an ideal and nadir point to the river pollution problem for testing purposes."""
    problem = river_pollution_problem()
    return problem.model_copy(
        update={
            "objectives": [
                objective.model_copy(update={"ideal": 0.5, "nadir": 5.5}) for objective in problem.objectives
            ]
        }
    )


@pytest.mark.scalarization
def test_add_asf_nondiff(river_w_fake_ideal_and_nadir):
    """Tests that the achievement scalarization function is added correctly."""
    problem = river_w_fake_ideal_and_nadir

    # min, min, max, max, min
    reference_point = {"f_1": 1.9, "f_2": 2.9, "f_3": 3.1, "f_4": 2.3, "f_5": 1.1}
    problem, target = add_asf_nondiff(problem, symbol="asf", reference_point=reference_point, delta=0.1, rho=2.2)

    assert target == problem.scalarization_funcs[0].symbol
    assert "Max" in flatten(problem.scalarization_funcs[0].func)
    assert 0.1 in flatten(problem.scalarization_funcs[0].func)
    assert 2.2 in flatten(problem.scalarization_funcs[0].func)

    for key, value in reference_point.items():
        assert f"{key}_min" in flatten(problem.scalarization_funcs[0].func)
        assert value in flatten(problem.scalarization_funcs[0].func)


@pytest.mark.scalarization
@pytest.mark.parametrize("q_1", [10, 10.0, 2.5])
def test_add_asf_nondiff_reference_in_aug_value(q_1):
    """Tests that the ASF with the reference point in the augmentation term evaluates correctly."""
    problem = Problem(
        name="asf test",
        description="One minimized and one maximized objective.",
        variables=[
            Variable(name="x_1", symbol="x_1", variable_type=VariableTypeEnum.real),
            Variable(name="x_2", symbol="x_2", variable_type=VariableTypeEnum.real),
        ],
        objectives=[
            Objective(name="f_1", symbol="f_1", func="x_1", maximize=False),
            Objective(name="f_2", symbol="f_2", func="x_2", maximize=True),
        ],
    )
    q_2 = 4
    ideal = {"f_1": 0.0, "f_2": -20.0}
    nadir = {"f_1": 20.0, "f_2": 0.0}
    delta, rho = 0.5, 0.1

    problem, target = add_asf_nondiff(
        problem,
        symbol="asf",
        reference_point={"f_1": q_1, "f_2": q_2},
        ideal=ideal,
        nadir=nadir,
        delta=delta,
        rho=rho,
        reference_in_aug=True,
    )

    x_1, x_2 = 7.0, 6.0
    result = PolarsEvaluator(problem).evaluate(pl.DataFrame({"x_1": [x_1], "x_2": [x_2]}))

    # in the minimized space: f_1 = x_1, f_2 = -x_2, q_2 -> -q_2
    terms = [
        (x_1 - q_1) / (nadir["f_1"] - (ideal["f_1"] - delta)),
        (-x_2 - (-q_2)) / (nadir["f_2"] - (ideal["f_2"] - delta)),
    ]
    expected = max(terms) + rho * sum(terms)

    npt.assert_allclose(result[target][0], expected)


@pytest.mark.scalarization
def test_add_asf_generic_nondiff(river_w_fake_ideal_and_nadir):
    """Tests that the generic achievement scalarization function is added correctly."""
    problem = river_w_fake_ideal_and_nadir

    # min, min, max, max, min
    reference_point = {"f_1": 1.9, "f_2": 2.9, "f_3": 3.1, "f_4": 2.3, "f_5": 1.1}
    weights = {"f_1": 9.19, "f_2": 9.2, "f_3": 1.3, "f_4": 3.2, "f_5": 0.11}
    problem, target = add_asf_generic_nondiff(
        problem, symbol="asf", reference_point=reference_point, weights=weights, rho=2.2
    )

    assert target == problem.scalarization_funcs[0].symbol
    assert "Max" in flatten(problem.scalarization_funcs[0].func)
    assert 2.2 in flatten(problem.scalarization_funcs[0].func)

    for key, value in reference_point.items():
        assert f"{key}_min" in flatten(problem.scalarization_funcs[0].func)
        assert value in flatten(problem.scalarization_funcs[0].func)

    for key, value in weights.items():
        assert f"{key}_min" in flatten(problem.scalarization_funcs[0].func)
        assert value in flatten(problem.scalarization_funcs[0].func)

    n_objectives = 4
    n_variables = 5
    problem = dtlz2(n_variables=n_variables, n_objectives=n_objectives)
    reference_point = {"f_1": 0.4, "f_2": 0.8, "f_3": 0.7, "f_4": 0.75}
    reference_point_aug = {"f_1": 1.4, "f_2": 0.2, "f_3": 1.7, "f_4": 0.075}
    weights = {"f_1": 0.3, "f_2": 0.2, "f_3": 0.1, "f_4": 0.4}
    weights_aug = {"f_1": 0.2, "f_2": 0.3, "f_3": 0.4, "f_4": 0.1}

    problem_w_asf, target = add_asf_generic_nondiff(
        problem,
        symbol="asf",
        reference_point=reference_point,
        weights=weights,
        rho=1.0,  # set rho as a greater scalar to be able to see the differences in values for these tests
    )
    # asf with a different reference point and different weights used in the augmentation term
    problem_w_asf_aug, target_aug = add_asf_generic_nondiff(
        problem,
        symbol="asf",
        reference_point=reference_point,
        weights=weights,
        reference_point_aug=reference_point_aug,
        weights_aug=weights_aug,
        rho=1.0,  # set rho as a greater scalar to be able to see the differences in values for these tests
    )
    # asf with different weights used in the augmentation term
    problem_w_asf_diff_w, target_diff_w = add_asf_generic_nondiff(
        problem,
        symbol="asf",
        reference_point=reference_point,
        weights=weights,
        weights_aug=weights_aug,
        rho=1.0,  # set rho as a greater scalar to be able to see the differences in values for these tests
    )
    # asf with a different reference point used in the augmentation term
    problem_w_asf_diff_r, target_diff_r = add_asf_generic_nondiff(
        problem,
        symbol="asf",
        reference_point=reference_point,
        weights=weights,
        reference_point_aug=reference_point_aug,
        rho=1.0,  # set rho as a greater scalar to be able to see the differences in values for these tests
    )
    # asf with the same reference point used in the augmentation term
    problem_w_asf_same_r, target_same_r = add_asf_generic_nondiff(
        problem,
        symbol="asf",
        reference_point=reference_point,
        weights=weights,
        reference_point_aug=reference_point,
        rho=1.0,  # set rho as a greater scalar to be able to see the differences in values for these tests
    )

    solver = ScipyMinimizeSolver(problem_w_asf)
    solver_aug = ScipyMinimizeSolver(problem_w_asf_aug)
    solver_diff_w = ScipyMinimizeSolver(problem_w_asf_diff_w)
    solver_diff_r = ScipyMinimizeSolver(problem_w_asf_diff_r)
    solver_same_r = ScipyMinimizeSolver(problem_w_asf_same_r)

    res = solver.solve(target)
    xs = res.optimal_variables
    fs = res.optimal_objectives

    res_aug = solver_aug.solve(target_aug)
    xs_aug = res_aug.optimal_variables
    fs_aug = res_aug.optimal_objectives

    res_diff_w = solver_diff_w.solve(target_diff_w)
    xs_diff_w = res_diff_w.optimal_variables
    fs_diff_w = res_diff_w.optimal_objectives

    res_diff_r = solver_diff_r.solve(target_diff_r)
    xs_diff_r = res_diff_r.optimal_variables
    fs_diff_r = res_diff_r.optimal_objectives

    res_same_r = solver_same_r.solve(target_same_r)
    xs_same_r = res_same_r.optimal_variables
    fs_same_r = res_same_r.optimal_objectives

    # check optimality of solutions
    assert all(np.isclose(xs[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    assert all(np.isclose(xs_aug[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs_aug[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    assert all(np.isclose(xs_diff_w[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs_diff_w[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    assert all(np.isclose(xs_diff_r[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs_diff_r[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    assert all(np.isclose(xs_same_r[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs_same_r[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    # check that reference point and/or different weights in augmentation term returns a different solution
    xs = [xs[var.symbol] for var in problem_w_asf.variables]
    xs_aug = [xs_aug[var.symbol] for var in problem_w_asf.variables]
    xs_diff_w = [xs_diff_w[var.symbol] for var in problem_w_asf.variables]
    xs_diff_r = [xs_diff_r[var.symbol] for var in problem_w_asf.variables]
    xs_same_r = [xs_same_r[var.symbol] for var in problem_w_asf.variables]

    assert xs != xs_aug != xs_diff_w != xs_diff_r != xs_same_r


@pytest.mark.scalarization
def test_add_asf_generic_diff():
    """Test that the differentiable variant of the generic achievement scalarizing...

    Test that the differentiable variant of the generic achievement scalarizing
    function produced Pareto optimal solutions.
    """
    n_objectives = 4
    n_variables = 5
    problem = dtlz2(n_variables=n_variables, n_objectives=n_objectives)
    reference_point = {"f_1": 0.4, "f_2": 0.8, "f_3": 0.7, "f_4": 0.75}
    reference_point_aug = {"f_1": 1.4, "f_2": 0.2, "f_3": 1.7, "f_4": 0.075}
    weights = {"f_1": 0.3, "f_2": 0.2, "f_3": 0.1, "f_4": 0.4}
    weights_aug = {"f_1": 0.2, "f_2": 0.3, "f_3": 0.4, "f_4": 0.1}

    problem_w_asf, target = add_asf_generic_diff(
        problem, symbol="asf", reference_point=reference_point, weights=weights
    )
    # asf with a different reference point and different weights used in the augmentation term
    problem_w_asf_aug, target = add_asf_generic_diff(
        problem,
        symbol="asf",
        reference_point=reference_point,
        weights=weights,
        reference_point_aug=reference_point_aug,
        weights_aug=weights_aug,
    )
    # asf with different weights used in the augmentation term
    problem_w_asf_diff_w, target = add_asf_generic_diff(
        problem, symbol="asf", reference_point=reference_point, weights=weights, weights_aug=weights_aug
    )
    # asf with a different reference point used in the augmentation term
    problem_w_asf_diff_r, target = add_asf_generic_diff(
        problem, symbol="asf", reference_point=reference_point, weights=weights, reference_point_aug=reference_point_aug
    )
    # asf with the same reference point used in the augmentation term
    problem_w_asf_same_r, target = add_asf_generic_diff(
        problem, symbol="asf", reference_point=reference_point, weights=weights, reference_point_aug=reference_point
    )

    solver = ScipyMinimizeSolver(problem_w_asf)
    solver_aug = ScipyMinimizeSolver(problem_w_asf_aug)
    solver_diff_w = ScipyMinimizeSolver(problem_w_asf_diff_w)
    solver_diff_r = ScipyMinimizeSolver(problem_w_asf_diff_r)
    solver_same_r = ScipyMinimizeSolver(problem_w_asf_same_r)

    res = solver.solve(target)
    xs = res.optimal_variables
    fs = res.optimal_objectives

    res_aug = solver_aug.solve(target)
    xs_aug = res_aug.optimal_variables
    fs_aug = res_aug.optimal_objectives

    res_diff_w = solver_diff_w.solve(target)
    xs_diff_w = res_diff_w.optimal_variables
    fs_diff_w = res_diff_w.optimal_objectives

    res_diff_r = solver_diff_r.solve(target)
    xs_diff_r = res_diff_r.optimal_variables
    fs_diff_r = res_diff_r.optimal_objectives

    res_same_r = solver_same_r.solve(target)
    xs_same_r = res_same_r.optimal_variables
    fs_same_r = res_same_r.optimal_objectives

    # check optimality of solutions
    assert all(np.isclose(xs[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    assert all(np.isclose(xs_aug[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs_aug[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    assert all(np.isclose(xs_diff_w[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs_diff_w[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    assert all(np.isclose(xs_diff_r[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs_diff_r[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    assert all(np.isclose(xs_same_r[f"x_{i}"], 0.5) for i in range(n_objectives, n_variables + 1))
    npt.assert_almost_equal(sum(fs_same_r[obj.symbol] ** 2 for obj in problem_w_asf.objectives) ** 0.5, 1.0)

    # check that reference point and/or different weights in augmentation term returns a different solution
    fs = [res.optimal_objectives[obj.symbol] for obj in problem_w_asf.objectives]
    fs_aug = [res_aug.optimal_objectives[obj.symbol] for obj in problem_w_asf.objectives]
    fs_diff_w = [res_diff_w.optimal_objectives[obj.symbol] for obj in problem_w_asf.objectives]
    fs_diff_r = [res_diff_r.optimal_objectives[obj.symbol] for obj in problem_w_asf.objectives]
    fs_diff_r = [res_diff_r.optimal_objectives[obj.symbol] for obj in problem_w_asf.objectives]

    assert fs != fs_aug != fs_diff_w != fs_diff_r != fs_same_r


@pytest.mark.scalarization
def test_create_ws():
    """Tests that the weighted sum scalarization is added correctly."""
    problem = simple_test_problem()
    ws = {"f_1": 0.011, "f_2": 2.2, "f_3": 1.1, "f_4": 3.9, "f_5": 7.2}

    problem, target = add_weighted_sums(problem, symbol="ws", weights=ws)

    assert problem.scalarization_funcs[0].symbol == target

    for key, value in ws.items():
        assert f"{key}_min" in flatten(problem.scalarization_funcs[0].func)
        assert value in flatten(problem.scalarization_funcs[0].func)


@pytest.mark.scalarization
def test_add_scalarization_function(river_w_fake_ideal_and_nadir):
    """Tests that scalarization functions are added correctly."""
    problem = river_w_fake_ideal_and_nadir

    ws = {"f_1": 1, "f_2": 2, "f_3": 1, "f_4": 3, "f_5": 5}

    ref_point = {"f_1": 1, "f_2": 2, "f_3": 3, "f_4": 4, "f_5": 5}

    problem, symbol_ws = add_weighted_sums(problem, symbol="WS", weights=ws)
    problem, symbol_asf = add_asf_nondiff(problem, reference_point=ref_point, symbol="ASF")

    assert len(problem.scalarization_funcs) == 2  # there should be two scalarization functions now
    assert problem.scalarization_funcs[0].name == "Weighted sums scalarization function"
    assert problem.scalarization_funcs[1].name == "Achievement scalarizing function"
    assert problem.scalarization_funcs[0].symbol == symbol_ws
    assert problem.scalarization_funcs[1].symbol == symbol_asf


@pytest.mark.scalarization
@pytest.mark.slow
def test_add_epsilon_constraint_and_solve():
    """Tests the epsilon constraint scalarization and solving it."""
    problem = simple_test_problem()

    epsilons = {"f_1": 5.0, "f_2": None, "f_3": -4.0, "f_4": 4.3, "f_5": -3}
    eps_symbols = {"f_1": "f_1_eps", "f_2": None, "f_3": "f_3_eps", "f_4": "f_4_eps", "f_5": "f_5_eps"}
    objective_symbol = "f_2"
    target = "f_2_target"

    problem_w_cons, target, eps_symbols = add_epsilon_constraints(
        problem, target, eps_symbols, objective_symbol, epsilons
    )

    solver = ScipyMinimizeSolver(problem_w_cons)

    res = solver.solve(target)

    # check that constraints are ok
    cons_values = [res.constraint_values[s] for s in eps_symbols]

    atol = 1e-9
    shifted = np.array(cons_values) - atol

    assert np.all(shifted < 0)


@pytest.mark.scalarization
def test_add_epsilon_constraints():
    """The the correct functioning of adding the epsilon constraint scalarization."""
    _problem = simple_test_problem()

    epsilons = {"f_1": 5.0, "f_2": None, "f_3": -4.0, "f_4": 4.3, "f_5": -3}
    eps_symbols = {"f_1": "f_1_eps", "f_2": None, "f_3": "f_3_eps", "f_4": "f_4_eps", "f_5": "f_5_eps"}
    objective_symbol = "f_2"
    target = "f_2_target"

    problem, target, eps_symbols = add_epsilon_constraints(_problem, target, eps_symbols, objective_symbol, epsilons)

    assert len(problem.constraints) == 4

    assert problem.constraints[0].symbol == "f_1_eps"
    assert problem.constraints[0].name == "Epsilon for f_1"
    assert problem.constraints[0].func == ["Add", "f_1_min", ["Negate", 5.0]]
    assert problem.constraints[0].cons_type == ConstraintTypeEnum.LTE

    assert problem.constraints[1].symbol == "f_3_eps"
    assert problem.constraints[1].name == "Epsilon for f_3"
    assert problem.constraints[1].func == ["Add", "f_3_min", ["Negate", -4]]
    assert problem.constraints[1].cons_type == ConstraintTypeEnum.LTE

    assert problem.constraints[2].symbol == "f_4_eps"
    assert problem.constraints[2].name == "Epsilon for f_4"
    assert problem.constraints[2].func == ["Add", "f_4_min", ["Negate", 4.3]]
    assert problem.constraints[2].cons_type == ConstraintTypeEnum.LTE

    assert problem.constraints[3].symbol == "f_5_eps"
    assert problem.constraints[3].name == "Epsilon for f_5"
    assert problem.constraints[3].func == ["Add", "f_5_min", ["Negate", -3]]
    assert problem.constraints[3].cons_type == ConstraintTypeEnum.LTE

    assert _problem.constraints is None


@pytest.mark.scalarization
@pytest.mark.nimbus
def test_nimbus_sf_init():
    """Test that the scalarization function is build correctly."""
    problem = river_pollution_problem()

    classifications = {
        "f_1": ("<", None),
        "f_2": ("<=", 42.1),
        "f_3": (">=", 22.2),
        "f_4": ("0", None),
        "f_5": ("=", None),
    }

    current_objective_vector = {"f_1": 69, "f_2": 111, "f_3": 999, "f_4": 0, "f_5": 123}

    problem_w_sf, _target = add_nimbus_sf_diff(problem, "target", classifications, current_objective_vector)

    # six constraints should have been added in total (originally no constraints)
    assert len(problem_w_sf.constraints) == 6

    # check for correct constraint symbols
    constraint_symbols = [c.symbol for c in problem_w_sf.constraints]

    assert "f_1_lt" in constraint_symbols
    assert "f_1_eq" in constraint_symbols
    assert "f_2_lte" in constraint_symbols
    assert "f_2_eq" in constraint_symbols
    assert "f_3_gte" in constraint_symbols
    assert "f_5_eq" in constraint_symbols

    assert "_alpha" in flatten(problem_w_sf.get_constraint("f_1_lt").func)
    assert "f_1_min" in flatten(problem_w_sf.get_constraint("f_1_lt").func)

    assert "f_1_min" in flatten(problem_w_sf.get_constraint("f_1_eq").func)
    assert 69 in flatten(problem_w_sf.get_constraint("f_1_eq").func)

    assert "_alpha" in flatten(problem_w_sf.get_constraint("f_2_lte").func)
    assert "f_2_min" in flatten(problem_w_sf.get_constraint("f_2_lte").func)
    assert 42.1 in flatten(problem_w_sf.get_constraint("f_2_lte").func)

    assert "f_2_min" in flatten(problem_w_sf.get_constraint("f_2_eq").func)
    assert 111 in flatten(problem_w_sf.get_constraint("f_2_eq").func)

    assert "f_3_min" in flatten(problem_w_sf.get_constraint("f_3_gte").func)
    assert 22.2 in flatten(problem_w_sf.get_constraint("f_3_gte").func)

    assert "f_5_min" in flatten(problem_w_sf.get_constraint("f_5_eq").func)
    assert 123 in flatten(problem_w_sf.get_constraint("f_5_eq").func)

    assert problem_w_sf.get_variable("_alpha") is not None

    assert problem_w_sf.get_scalarization("target") is not None

    assert all(
        f"{obj.symbol}_min" in flatten(problem_w_sf.get_scalarization("target").func) for obj in problem_w_sf.objectives
    )

    # should raise error, missing classification
    classifications = {
        "f_1": ("<", None),
        "f_2": ("<=", 42.1),
        "f_4": ("0", None),
        "f_5": ("=", None),
    }
    with pytest.raises(ScalarizationError):
        _ = add_nimbus_sf_diff(problem, "target", classifications, current_objective_vector)

    # should raise error, invalid classifications
    classifications = {
        "f_1": ("<", None),
        "f_2": ("<=", 42.1),
        "f_3": ("<=", 22.2),
        "f_4": ("<", None),
        "f_5": ("<", None),
    }
    with pytest.raises(ScalarizationError):
        _ = add_nimbus_sf_diff(problem, "target", classifications, current_objective_vector)


@pytest.mark.scalarization
@pytest.mark.nimbus
@pytest.mark.slow
def test_nimbus_sf_solve():
    """Check that the NIMBUS scalarization finds Pareto optimal solutions."""
    problem = momip_ti7()
    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")

    weights = {"f_1": 0.25, "f_2": 0.5, "f_3": 0.25}
    problem_w_sum, t_sum = add_weighted_sums(problem, "target", weights)

    solver = PyomoBonminSolver(problem_w_sum, sol_options)

    results = solver.solve(t_sum)
    assert results.success

    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    initial_solution = results.optimal_objectives

    # improve f_1, let f_2 worsen until limit, let f_3 worsen until limit
    f_2_limit = 1.2
    f_3_limit = -0.3
    classifications = {"f_1": ("<", None), "f_2": (">=", f_2_limit), "f_3": (">=", f_3_limit)}

    problem_w_sf, sf_target = add_nimbus_sf_diff(
        problem, "target", classifications=classifications, current_objective_vector=initial_solution
    )

    solver = PyomoBonminSolver(problem_w_sf, sol_options)

    results = solver.solve(sf_target)

    assert results.success
    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0, decimal=6)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    new_solution = results.optimal_objectives

    # check that solution adheres to the classifications
    assert new_solution["f_1"] < initial_solution["f_1"]  # f_1 has improved
    # f_2 must be either f_2_limit or better
    assert np.isclose(new_solution["f_2"], f_2_limit, atol=1e-6) or new_solution["f_2"] < f_2_limit
    # f_3 must be either f_3_limit or better
    assert np.isclose(new_solution["f_3"], f_3_limit, atol=1e-6) or new_solution["f_3"] < f_3_limit

    # worsen f_1, let f_2 keep, improve f_3 until -0.5
    f_1_limit = -0.6
    f_3_limit = -0.5
    new_classifications = {"f_1": (">=", f_1_limit), "f_2": ("=", None), "f_3": ("<=", f_3_limit)}

    problem_w_sf, sf_target = add_nimbus_sf_diff(problem, "target", new_classifications, new_solution)

    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")
    solver = PyomoBonminSolver(problem_w_sf, sol_options)

    results = solver.solve(sf_target)

    assert results.success
    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0, decimal=6)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    new_new_solution = results.optimal_objectives

    # f_1 should be worse
    assert new_new_solution["f_1"] > new_solution["f_1"]
    assert np.isclose(new_new_solution["f_1"], f_1_limit, atol=1e-6) or new_new_solution["f_1"] < f_1_limit

    # f_2 should stay the same
    npt.assert_almost_equal(new_new_solution["f_2"], new_solution["f_2"], decimal=6)

    # f_3 must have improved
    assert new_new_solution["f_3"] < new_solution["f_3"]


@pytest.mark.scalarization
@pytest.mark.nimbus
@pytest.mark.slow
def test_stom_sf_diff():
    """Test that STOM results in correct solutions."""
    problem = momip_ti7()

    first_reference_point = {"f_1": -2.0, "f_2": 2.0, "f_3": 0.0}

    problem_w_sf, target = add_stom_sf_diff(problem, "target", first_reference_point)

    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")
    solver = PyomoBonminSolver(problem_w_sf, sol_options)

    results = solver.solve(target)

    assert results.success

    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0, decimal=6)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    first_solution = results.optimal_objectives

    assert results.success

    second_reference_point = {"f_1": -1.0, "f_2": -1.0, "f_3": -1.5}

    problem_w_sf, target = add_stom_sf_diff(problem, "target", second_reference_point)

    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")
    solver = PyomoBonminSolver(problem_w_sf, sol_options)

    results = solver.solve(target)

    assert results.success

    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0, decimal=6)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    second_solution = results.optimal_objectives

    assert first_solution["f_1"] < second_solution["f_1"]  # f_1 should have worsened
    assert first_solution["f_2"] > second_solution["f_2"]  # f_2 should have worsened
    assert first_solution["f_3"] > second_solution["f_3"]  # f_3 should have improved


@pytest.fixture
def stom_maximize_problem():
    """Linear problem with a minimized and a maximized objective.

    The ideal of f_1 lies below its attainable range, so the max term of STOM is determined
    by f_1 alone and every x_2 ties; only the augmentation term can pick the Pareto optimal x_2 = -1.
    """
    return Problem(
        name="STOM maximize test problem",
        description="For testing the STOM augmentation term with a maximized objective.",
        variables=[
            Variable(name="x_1", symbol="x_1", variable_type=VariableTypeEnum.real, lowerbound=1, upperbound=2),
            Variable(name="x_2", symbol="x_2", variable_type=VariableTypeEnum.real, lowerbound=-3, upperbound=-1),
        ],
        objectives=[
            Objective(name="f_1", symbol="f_1", func="x_1", ideal=0, nadir=2, is_linear=True),
            Objective(name="f_2", symbol="f_2", func="x_2", maximize=True, ideal=-1, nadir=-3, is_linear=True),
        ],
    )


@pytest.mark.scalarization
@pytest.mark.parametrize("add_stom", [add_stom_sf_diff, add_stom_sf_nondiff])
def test_stom_augmentation_maximized_objective(stom_maximize_problem, add_stom):
    """Test that the STOM augmentation weights are computed in the minimization-corrected space."""
    rho, delta = 0.1, 1e-6
    rp = {"f_1": 0.25, "f_2": -2.0}
    problem_w_sf, target = add_stom(stom_maximize_problem, "target", rp, rho=rho, delta=delta)

    # corrected rp = (0.25, 2), corrected ideal = (0, 1)
    weights = {"f_1": 1 / (0.25 - 0 + delta), "f_2": 1 / (2 - 1 + delta)}
    assert all(w > 0 for w in weights.values())

    xs = {"x_1": [1.0, 1.0, 2.0], "x_2": [-1.0, -3.0, -2.0]}
    if add_stom is add_stom_sf_diff:
        xs["_alpha"] = [0.0, 0.0, 0.0]
    res = PolarsEvaluator(problem_w_sf).evaluate(xs)

    for x_1, x_2, value in zip(xs["x_1"], xs["x_2"], res[target], strict=True):
        aug = weights["f_1"] * x_1 + weights["f_2"] * -x_2
        if add_stom is add_stom_sf_nondiff:
            expected = max(weights["f_1"] * (x_1 + delta), weights["f_2"] * (-x_2 - (1 - delta))) + rho * aug
        else:
            expected = rho * aug
        npt.assert_allclose(value, expected)


@pytest.mark.scalarization
def test_stom_augmentation_maximized_objective_solution(stom_maximize_problem):
    """Test that the STOM augmentation term picks the Pareto optimal solution for a maximized objective."""
    rp = {"f_1": 0.25, "f_2": -2.0}
    problem_w_sf, target = add_stom_sf_diff(stom_maximize_problem, "target", rp, rho=0.1)

    solver = guess_best_solver(problem_w_sf)(problem_w_sf)
    result = solver.solve(target)

    assert result.success
    npt.assert_allclose(result.optimal_objectives["f_1"], 1.0, atol=1e-6)
    npt.assert_allclose(result.optimal_objectives["f_2"], -1.0, atol=1e-6)


@pytest.mark.scalarization
@pytest.mark.nimbus
def test_guess_sf_init():
    """Test that the GUESS scalarization is initialized correctly."""
    problem = river_pollution_problem()

    rp = {"f_1": 5.0, "f_2": 3.0, "f_3": 2.5, "f_4": -5.0, "f_5": 0.35}

    problem_w_sf, _target = add_guess_sf_diff(problem, "target", rp)

    assert len(problem_w_sf.constraints) == 4

    rp = {"f_1": 5.0, "f_2": 3.0, "f_3": 2.5, "f_4": -5.0, "f_5": 0.25}

    problem_w_sf, _target = add_guess_sf_diff(problem, "target", rp)

    assert len(problem_w_sf.constraints) == 5

    rp = {"f_1": 4.75, "f_2": 2.85, "f_3": 0.32, "f_4": -9.70, "f_5": 0.25}

    problem_w_sf, _target = add_guess_sf_diff(problem, "target", rp)

    assert len(problem_w_sf.constraints) == 1


@pytest.mark.scalarization
@pytest.mark.nimbus
@pytest.mark.slow
def test_guess_sf_diff():
    """Test that GUESS results in correct solutions."""
    problem = momip_ti7()

    first_reference_point = {"f_1": -2.0, "f_2": 2.0, "f_3": 0.0}

    problem_w_sf, target = add_guess_sf_diff(problem, "target", first_reference_point)

    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")
    solver = PyomoBonminSolver(problem_w_sf, sol_options)

    results = solver.solve(target)

    assert results.success

    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0, decimal=6)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    first_solution = results.optimal_objectives

    assert results.success

    second_reference_point = {"f_1": -1.0, "f_2": -1.0, "f_3": -1.5}

    problem_w_sf, target = add_guess_sf_diff(problem, "target", second_reference_point)

    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")
    solver = PyomoBonminSolver(problem_w_sf, sol_options)

    results = solver.solve(target)

    assert results.success

    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0, decimal=6)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    second_solution = results.optimal_objectives

    assert first_solution["f_1"] < second_solution["f_1"]  # f_1 should have worsened
    assert first_solution["f_2"] > second_solution["f_2"]  # f_2 should have worsened
    assert first_solution["f_3"] > second_solution["f_3"]  # f_3 should have improved


@pytest.mark.scalarization
@pytest.mark.nimbus
def test_achievement_sf_init():
    """Test that the achievement scalarization is initialized correctly."""
    problem = river_pollution_problem()

    rp = {"f_1": -5.0, "f_2": -3.0, "f_3": 2.5, "f_4": -5.0, "f_5": 0.35}

    problem_w_sf, _target = add_asf_diff(problem, "target", rp)

    # one for each objective function
    assert len(problem_w_sf.constraints) == 5


@pytest.mark.scalarization
@pytest.mark.nimbus
@pytest.mark.slow
def test_achievement_sf_diff():
    """Test that ASF results in correct solutions."""
    problem = momip_ti7()

    first_reference_point = {"f_1": -2.0, "f_2": 2.0, "f_3": 0.0}

    problem_w_sf, target = add_asf_diff(problem, "target", first_reference_point)

    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")
    solver = PyomoBonminSolver(problem_w_sf, sol_options)

    results = solver.solve(target)

    assert results.success

    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0, decimal=6)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    first_solution = results.optimal_objectives

    assert results.success

    second_reference_point = {"f_1": -1.0, "f_2": -1.0, "f_3": -1.5}

    problem_w_sf, target = add_asf_diff(problem, "target", second_reference_point)

    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")
    solver = PyomoBonminSolver(problem_w_sf, sol_options)

    results = solver.solve(target)

    assert results.success

    xs = results.optimal_variables
    npt.assert_almost_equal(xs["x_1"] ** 2 + xs["x_2"] ** 2 + xs["x_3"] ** 2, 1.0, decimal=6)
    assert (xs["x_4"], xs["x_5"], xs["x_6"]) in [(0, 0, -1), (0, -1, 0), (-1, 0, 0)]

    second_solution = results.optimal_objectives

    assert first_solution["f_1"] < second_solution["f_1"]  # f_1 should have worsened
    assert first_solution["f_2"] > second_solution["f_2"]  # f_2 should have worsened
    assert first_solution["f_3"] > second_solution["f_3"]  # f_3 should have improved


@pytest.mark.scalarization
@pytest.mark.nimbus
@pytest.mark.slow
def test_nimbus_sf_nondiff_solve():
    """Check that the non-differentiable NIMBUS scalarization leads to the solution the classification asks for.

    DTLZ2 (3 variables, 3 objectives) has the Pareto front f_1^2 + f_2^2 + f_3^2 = 1, reached when x_3 = 0.5.
    Starting from a known Pareto optimal point, f_1 and f_2 are to improve and f_3 may worsen up to 0.9. The
    scalarization then has a unique optimum on the front: f_3 = 0.9 and f_1 = f_2 = sqrt((1 - 0.9^2) / 2).

    The classifications are chosen so that the optimum is unique. If, e.g., only f_2 is to improve and the others
    may change freely, any x_3 attains f_2 = 0, and where a stochastic solver ends up depends on its path.
    """
    problem = dtlz2(3, 3)

    # Pareto optimal current point at x = (0.5, 0.5, 0.5)
    current_xs = {"x_1": 0.5, "x_2": 0.5, "x_3": 0.5}
    current = {"f_1": 0.5, "f_2": 0.5, "f_3": np.sqrt(2) / 2}

    reservation_f_3 = 0.9
    classifications = {"f_1": ("<", None), "f_2": ("<", None), "f_3": (">=", reservation_f_3)}

    problem_w_sf, sf_target = add_nimbus_sf_nondiff(
        problem, "target", classifications=classifications, current_objective_vector=current
    )

    # one constraint per objective to improve, and one for the reservation level
    assert len(problem_w_sf.constraints) == 3

    # the exact optimum of the scalarization
    opt_f_12 = np.sqrt((1 - reservation_f_3**2) / 2)
    optimum = {"f_1": opt_f_12, "f_2": opt_f_12, "f_3": reservation_f_3}
    optimum_xs = {"x_1": 2 / np.pi * np.arcsin(reservation_f_3), "x_2": 0.5, "x_3": 0.5}

    # check the formulation without a solver: the current point and the optimum are feasible,
    # and the optimum has a lower scalarization value than the current point
    evaluator = SympyEvaluator(problem_w_sf)
    for xs, fs in ((current_xs, current), (optimum_xs, optimum)):
        values = evaluator.evaluate(xs)
        for obj in problem.objectives:
            npt.assert_allclose(values[obj.symbol], fs[obj.symbol], atol=1e-9)
        for con in problem_w_sf.constraints:
            assert values[con.symbol] <= 1e-9

    assert evaluator.evaluate_target(optimum_xs, sf_target) < evaluator.evaluate_target(current_xs, sf_target)

    # a point that improves f_1 and f_2 but worsens f_3 past its reservation level is infeasible
    past_reservation = evaluator.evaluate({"x_1": 0.9, "x_2": 0.5, "x_3": 0.5})
    assert past_reservation["f_3"] > reservation_f_3
    assert any(past_reservation[con.symbol] > 0 for con in problem_w_sf.constraints)

    # solve with a stochastic solver; a budget of 2000 gets close to the optimum
    solver_options = NevergradGenericOptions(budget=2000, num_workers=1, optimizer="NGOpt", seed=67)
    results = NevergradGenericSolver(problem_w_sf, solver_options).solve(sf_target)

    assert results.success

    # feasible: f_1 and f_2 are no worse than currently, f_3 within its reservation level
    for con, value in results.constraint_values.items():
        assert value <= 1e-6, f"constraint {con} violated: {value}"

    found = results.optimal_objectives

    # f_1 and f_2 improved clearly
    assert found["f_1"] < current["f_1"] - 0.1
    assert found["f_2"] < current["f_2"] - 0.1

    # close to the exact optimum, and so close to the Pareto front
    for obj in problem.objectives:
        npt.assert_allclose(found[obj.symbol], optimum[obj.symbol], atol=0.05)
    npt.assert_allclose(sum(found[obj.symbol] ** 2 for obj in problem.objectives), 1.0, atol=0.05)


@pytest.mark.scalarization
@pytest.mark.nimbus
@pytest.mark.slow
def test_stom_sf_nondiff_solve():
    """Test that the non-differentiable variant of STOM finds its optimum.

    On the DTLZ2 front (f_1^2 + f_2^2 + f_3^2 = 1, ideal 0), STOM's optimum is the point where all
    f_i / z_i are equal, i.e., the reference point scaled onto the front: z / ||z||.
    """
    problem = dtlz2(3, 3)

    rp = {"f_1": 0.2, "f_2": 0.5, "f_3": 0.7}

    problem_w_sf, target = add_stom_sf_nondiff(problem, "target", rp)

    # a budget of 250 lands up to 0.1 away from the optimum, depending on the hash seed
    solver_options = NevergradGenericOptions(budget=1000, num_workers=1, optimizer="NGOpt", seed=67)

    result = NevergradGenericSolver(problem_w_sf, solver_options).solve(target)

    assert result.success

    z = np.array([rp[obj.symbol] for obj in problem.objectives])
    optimum = z / np.linalg.norm(z)
    found = np.array([result.optimal_objectives[obj.symbol] for obj in problem.objectives])

    npt.assert_allclose(found, optimum, atol=0.02)
    npt.assert_allclose(np.sum(found**2), 1.0, atol=0.05)  # on the Pareto front

    # f_1 should be the lowest value
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]


@pytest.mark.scalarization
@pytest.mark.nimbus
@pytest.mark.slow
def test_guess_sf_nondiff_solve():
    """Test that the non-differentiable variant of GUESS finds its optimum.

    On the DTLZ2 front (f_1^2 + f_2^2 + f_3^2 = 1, nadir 1), GUESS's optimum is where the line from the
    nadir point through the reference point, f = 1 - t (1 - z), meets the front.
    """
    problem = dtlz2(3, 3)

    rp = {"f_1": 0.6, "f_2": 0.2, "f_3": 0.7}

    problem_w_sf, target = add_guess_sf_nondiff(problem, "target", rp)

    solver_options = NevergradGenericOptions(budget=250, num_workers=1, optimizer="NGOpt", seed=67)

    result = NevergradGenericSolver(problem_w_sf, solver_options).solve(target)

    assert result.success

    # ||1 - t d||^2 = 1 with d = 1 - z; the smaller root is where the line first meets the front
    d = 1 - np.array([rp[obj.symbol] for obj in problem.objectives])
    t = (d.sum() - np.sqrt(d.sum() ** 2 - 2 * (d @ d))) / (d @ d)
    optimum = 1 - t * d
    found = np.array([result.optimal_objectives[obj.symbol] for obj in problem.objectives])

    npt.assert_allclose(found, optimum, atol=0.02)
    npt.assert_allclose(np.sum(found**2), 1.0, atol=0.05)  # on the Pareto front

    # f_2 should be the lowest value
    assert result.optimal_objectives["f_2"] < result.optimal_objectives["f_1"]
    assert result.optimal_objectives["f_2"] < result.optimal_objectives["f_3"]


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_asf():
    """Test that the multiple decision maker asf scalarization function works."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)
    res = {"f_1": 0.52, "f_2": 0.6, "f_3": 0.72}
    rps = {
        "DM1": {"f_1": 0.1, "f_2": 0.4, "f_3": 0.8},
        "DM2": {"f_1": 0.1, "f_2": 0.6, "f_3": 0.3},
        "DM3": {"f_1": 0.9, "f_2": 0.3, "f_3": 0.6},
    }
    rps = list(rps.values())
    # max reservations
    agg_bounds = {"f_1": 0.9, "f_2": 0.6, "f_3": 0.8}

    problem_w_group_sf_3rp, group_sf_3rp = add_group_asf(problem, "group_sf", rps, agg_bounds)

    solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt", seed=67)

    solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    result = solver_group_sf_3rp.solve(group_sf_3rp)
    assert result.success

    fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    for obj in problem.objectives:
        assert np.isclose(res[obj.symbol], fs_group_sf_3rp[obj.symbol], atol=1e-1)
        # assert np.isclose(fs_group_sf_3rp[obj.symbol], res[obj.symbol], atol=1e-3) nevergrad is bad

    # f_1 should be the lowest value
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_asf_agg():
    """Test that the multiple decision maker asf agg scalarization function works."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)
    res = {"f_1": 0.52, "f_2": 0.45, "f_3": 0.72}
    rps = {
        "DM1": {"f_1": 0.1, "f_2": 0.4, "f_3": 0.8},
        "DM2": {"f_1": 0.1, "f_2": 0.45, "f_3": 0.3},
        "DM3": {"f_1": 0.9, "f_2": 0.3, "f_3": 0.6},
    }
    rps = list(rps.values())
    # min aspirations
    agg_rps = {"f_1": 0.1, "f_2": 0.3, "f_3": 0.3}
    # max reservations
    agg_bounds = {"f_1": 0.9, "f_2": 0.45, "f_3": 0.8}

    problem_w_group_sf_3rp, group_sf_3rp = add_group_asf_agg(problem, "group_sf", agg_rps, agg_bounds)

    solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt", seed=67)

    solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    result = solver_group_sf_3rp.solve(group_sf_3rp)
    assert result.success

    fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    for obj in problem.objectives:
        assert np.isclose(res[obj.symbol], fs_group_sf_3rp[obj.symbol], atol=1e-1)
        # assert np.isclose(fs_group_sf_3rp[obj.symbol], res[obj.symbol], atol=1e-3) nevergrad is bad

    # f_2 should be the lowest value, f_1 < f_3
    assert result.optimal_objectives["f_2"] < result.optimal_objectives["f_1"]
    assert result.optimal_objectives["f_2"] < result.optimal_objectives["f_3"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_asf_diff():
    """Test that the multiple decision maker asf scalarization function works. Test both differentiable versions."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)
    res = {"f_1": 0.52, "f_2": 0.6, "f_3": 0.72}
    rps = {
        "DM1": {"f_1": 0.1, "f_2": 0.4, "f_3": 0.8},
        "DM2": {"f_1": 0.1, "f_2": 0.6, "f_3": 0.3},
        "DM3": {"f_1": 0.9, "f_2": 0.3, "f_3": 0.6},
    }
    rps = list(rps.values())
    # max reservations
    agg_bounds = {"f_1": 0.9, "f_2": 0.6, "f_3": 0.8}

    problem_w_group_sf, group_sf_3rp = add_group_asf_diff(problem, "group_sf", rps, agg_bounds)

    # solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt")
    # solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    solver_group_sf = PyomoBonminSolver(problem_w_group_sf)
    result = solver_group_sf.solve(group_sf_3rp)
    assert result.success

    fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    for obj in problem.objectives:
        assert np.isclose(res[obj.symbol], fs_group_sf_3rp[obj.symbol], atol=1e-1)
        # assert np.isclose(fs_group_sf_3rp[obj.symbol], res[obj.symbol], atol=1e-3) nevergrad is bad

    # f_1 should be the lowest value
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]

    # TEST add_group_asf_agg_diff

    agg_aspirations = {"f_1": 0.1, "f_2": 0.3, "f_3": 0.3}
    problem_w_group_sf, group_sf_3rp = add_group_asf_agg_diff(problem, "group_sf", agg_aspirations, agg_bounds)

    # solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt")
    # solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    solver_group_sf = PyomoBonminSolver(problem_w_group_sf)
    result = solver_group_sf.solve(group_sf_3rp)
    assert result.success

    fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    for obj in problem.objectives:
        assert np.isclose(res[obj.symbol], fs_group_sf_3rp[obj.symbol], atol=1e-1)
        # assert np.isclose(fs_group_sf_3rp[obj.symbol], res[obj.symbol], atol=1e-3) nevergrad is bad

    # all objective function values of the results should be worse or the same than aggregated aspirations
    assert result.optimal_objectives["f_1"] >= agg_aspirations["f_1"]
    assert result.optimal_objectives["f_2"] >= agg_aspirations["f_2"]
    assert result.optimal_objectives["f_3"] >= agg_aspirations["f_3"]


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_guess():
    """Test that the multiple decision maker GUESS scalarization function works."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)
    rps = {
        "DM1": {"f_1": 0.1, "f_2": 0.4, "f_3": 0.8},
        "DM2": {"f_1": 0.1, "f_2": 0.6, "f_3": 0.3},
        "DM3": {"f_1": 0.9, "f_2": 0.3, "f_3": 0.6},
    }
    rps = list(rps.values())
    # min aspirations
    agg_rps = {"f_1": 0.1, "f_2": 0.3, "f_3": 0.3}
    # max reservations
    agg_bounds = {"f_1": 0.9, "f_2": 0.6, "f_3": 0.8}

    problem_w_group_sf_3rp, group_sf_3rp = add_group_guess(problem, "group_sf", rps, agg_bounds)

    # solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="CMA")
    solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt", seed=67)
    solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    result = solver_group_sf_3rp.solve(group_sf_3rp)
    assert result.success

    _fs_group_sf_3rp = result.optimal_objectives

    #    # f_1 should be the lowest value
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]

    problem_w_group_sf_3rp, group_sf_3rp = add_group_guess_agg(problem, "group_sf", agg_rps, agg_bounds)

    # solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="CMA")
    solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt", seed=67)
    solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    result = solver_group_sf_3rp.solve(group_sf_3rp)
    assert result.success

    # f_2 should be the lowest value, f_1 < f_3
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_2"] < result.optimal_objectives["f_3"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_guess_diff():
    """Test that the multiple decision maker guess scalarization function works. Test both differentiable versions."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)
    res = {"f_1": 0.7, "f_2": 0.4, "f_3": 0.6}
    rps = {
        "DM1": {"f_1": 0.1, "f_2": 0.4, "f_3": 0.8},
        "DM2": {"f_1": 0.1, "f_2": 0.6, "f_3": 0.3},
        "DM3": {"f_1": 0.9, "f_2": 0.3, "f_3": 0.6},
    }
    rps = list(rps.values())
    # max reservations
    agg_bounds = {"f_1": 0.9, "f_2": 0.6, "f_3": 0.8}

    problem_w_group_sf, group_sf_3rp = add_group_guess_diff(problem, "group_sf", rps, agg_bounds)

    # solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt")
    # solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    solver_group_sf = PyomoIpoptSolver(problem_w_group_sf)
    result = solver_group_sf.solve(group_sf_3rp)
    assert result.success

    fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    for obj in problem.objectives:
        assert np.isclose(res[obj.symbol], fs_group_sf_3rp[obj.symbol], atol=1e-1)

    # f_1 should be the highest value
    assert result.optimal_objectives["f_1"] > result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_1"] > result.optimal_objectives["f_3"]

    # TEST add_group_guess_agg_diff

    agg_aspirations = {"f_1": 0.1, "f_2": 0.3, "f_3": 0.3}
    problem_w_group_sf, group_sf_3rp = add_group_guess_agg_diff(problem, "group_sf", agg_aspirations, agg_bounds)

    # solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt")
    # solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    solver_group_sf = PyomoIpoptSolver(problem_w_group_sf)
    result = solver_group_sf.solve(group_sf_3rp)
    assert result.success

    fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    for obj in problem.objectives:
        assert np.isclose(res[obj.symbol], fs_group_sf_3rp[obj.symbol], atol=1e-1)

    # all objective function values of the results should be worse or the same than aggregated aspirations
    assert result.optimal_objectives["f_1"] >= agg_aspirations["f_1"]
    assert result.optimal_objectives["f_2"] >= agg_aspirations["f_2"]
    assert result.optimal_objectives["f_3"] >= agg_aspirations["f_3"]


def _group_nimbus_scenario():
    """A two decision maker NIMBUS scenario on DTLZ2 (3 variables, 3 objectives) with a known optimum.

    The current point is Pareto optimal (x = (0.5, 0.5, 0.5)). Both decision makers want to improve f_1
    (and DM1 also f_2) and allow f_3 to worsen until 0.85. The group scalarization then minimizes
    max(f_1, f_2) subject to f_3 <= 0.85, which on the front f_1^2 + f_2^2 + f_3^2 = 1 has the unique
    optimum f_3 = 0.85, f_1 = f_2 = sqrt((1 - 0.85^2) / 2). Without the f_3 <= 0.85 constraints, the
    optimum would be f_1 = f_2 = 0, f_3 = 1.
    """
    problem = dtlz2(3, 3)
    current = {"f_1": 0.5, "f_2": 0.5, "f_3": np.sqrt(2) / 2}
    classifications = [
        {"f_1": ("<=", 0.3), "f_2": ("<", None), "f_3": (">=", 0.85)},
        {"f_1": ("<", None), "f_2": ("0", None), "f_3": (">=", 0.85)},
    ]
    agg_bounds = {"f_1": 1.0, "f_2": 1.0, "f_3": 0.85}
    opt_f_12 = np.sqrt((1 - 0.85**2) / 2)
    optimum = {"f_1": opt_f_12, "f_2": opt_f_12, "f_3": 0.85}

    return problem, current, classifications, agg_bounds, optimum


def _check_group_nimbus_result(problem, problem_w_group_sf, result, agg_bounds, optimum):
    """Check that the worsen-until constraints exist and hold, and that the optimum was found."""
    # one worsen-until constraint per decision maker that classified f_3 as '>='
    gte_constraints = sorted(c.symbol for c in problem_w_group_sf.constraints if c.symbol.endswith("_gte"))
    assert gte_constraints == ["f_3_1_gte", "f_3_2_gte"]

    assert result.success

    for con, value in result.constraint_values.items():
        assert value <= 1e-6, f"constraint {con} violated: {value}"

    found = result.optimal_objectives
    assert found["f_3"] <= agg_bounds["f_3"] + 1e-6

    for obj in problem.objectives:
        npt.assert_allclose(found[obj.symbol], optimum[obj.symbol], atol=0.02)


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_nimbus():
    """Test that the multiple decision maker NIMBUS scalarization respects the worsen-until bounds."""
    problem, current, classifications, agg_bounds, optimum = _group_nimbus_scenario()

    problem_w_group_sf, group_sf = add_group_nimbus(problem, "group_sf", classifications, current, agg_bounds)

    # NGOpt with a budget of 2000 reaches the optimum; a budget of 1000 stops about 0.1 away from it
    solver_options = NevergradGenericOptions(budget=2000, num_workers=1, optimizer="NGOpt", seed=67)
    result = NevergradGenericSolver(problem_w_group_sf, solver_options).solve(group_sf)

    _check_group_nimbus_result(problem, problem_w_group_sf, result, agg_bounds, optimum)


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_nimbus_diff():
    """Test that the differentiable multiple decision maker NIMBUS scalarization respects the worsen-until bounds."""
    problem, current, classifications, agg_bounds, optimum = _group_nimbus_scenario()

    problem_w_group_sf, group_sf = add_group_nimbus_diff(problem, "group_sf", classifications, current, agg_bounds)

    result = PyomoBonminSolver(problem_w_group_sf).solve(group_sf)

    _check_group_nimbus_result(problem, problem_w_group_sf, result, agg_bounds, optimum)


_TYPO_CLASSIFICATIONS = {"f_1": ("<", None), "f_2": ("0", None), "f_3": (">", 0.85)}
_TYPO_GROUP_CLASSIFICATION = {"f_1": ("improve", [0.3]), "f_2": ("improve", [0.4]), "f_3": ("worse", [0.85])}


@pytest.mark.scalarization
@pytest.mark.parametrize(
    "add_sf",
    [
        lambda p, cur: add_nimbus_sf_diff(p, "sf", _TYPO_CLASSIFICATIONS, cur),
        lambda p, cur: add_nimbus_sf_nondiff(p, "sf", _TYPO_CLASSIFICATIONS, cur),
        lambda p, cur: add_group_nimbus(p, "sf", [_TYPO_CLASSIFICATIONS], cur, {"f_1": 1.0, "f_2": 1.0, "f_3": 0.85}),
        lambda p, cur: add_group_nimbus_diff(
            p, "sf", [_TYPO_CLASSIFICATIONS], cur, {"f_1": 1.0, "f_2": 1.0, "f_3": 0.85}
        ),
        lambda p, cur: add_group_nimbus_sf(p, "sf", [_TYPO_CLASSIFICATIONS], cur),
        lambda p, cur: add_group_nimbus_compromise(p, "sf", _TYPO_GROUP_CLASSIFICATION, cur),
        lambda p, cur: add_group_nimbus_compromise_diff(p, "sf", _TYPO_GROUP_CLASSIFICATION, cur),
    ],
    ids=[
        "nimbus_sf_diff",
        "nimbus_sf_nondiff",
        "group_nimbus",
        "group_nimbus_diff",
        "group_nimbus_sf",
        "group_nimbus_compromise",
        "group_nimbus_compromise_diff",
    ],
)
def test_nimbus_unsupported_classification_raises(add_sf):
    """Test that the NIMBUS scalarizations reject an unsupported classification instead of ignoring it.

    The classification for f_3 has a typo ('>' instead of '>=', 'worse' instead of 'worsen'). Silently skipping it
    would drop the decision maker's bound on f_3.
    """
    problem = dtlz2(3, 3)
    current = {"f_1": 0.5, "f_2": 0.5, "f_3": np.sqrt(2) / 2}

    with pytest.raises(ScalarizationError, match="f_3"):
        add_sf(problem, current)


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_stom():
    """Test that the multiple decision maker STOM scalarization function works."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)
    res = {"f_1": 0.25, "f_2": 0.6, "f_3": 0.75}
    rps = {
        "DM1": {"f_1": 0.1, "f_2": 0.4, "f_3": 0.8},
        "DM2": {"f_1": 0.1, "f_2": 0.6, "f_3": 0.3},
        "DM3": {"f_1": 0.9, "f_2": 0.3, "f_3": 0.6},
    }
    rps = list(rps.values())
    # max reservations
    agg_bounds = {"f_1": 0.9, "f_2": 0.6, "f_3": 0.8}

    problem_w_group_sf_3rp, group_sf_3rp = add_group_stom(problem, "group_sf", rps, agg_bounds)

    solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt", seed=67)
    solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    result = solver_group_sf_3rp.solve(group_sf_3rp)
    assert result.success

    fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    for obj in problem.objectives:
        assert np.isclose(fs_group_sf_3rp[obj.symbol], res[obj.symbol], atol=1e-1)
    # f_1 should be the lowest value
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_stom_agg():
    """Test that the multiple decision maker STOM agg scalarization function works."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)
    res = {"f_1": 0.4, "f_2": 0.45, "f_3": 0.78}
    rps = {
        "DM1": {"f_1": 0.1, "f_2": 0.4, "f_3": 0.8},
        "DM2": {"f_1": 0.1, "f_2": 0.45, "f_3": 0.3},
        "DM3": {"f_1": 0.9, "f_2": 0.3, "f_3": 0.6},
    }
    rps = list(rps.values())
    # min aspirations
    agg_rps = {"f_1": 0.1, "f_2": 0.3, "f_3": 0.3}
    # max reservations
    agg_bounds = {"f_1": 0.9, "f_2": 0.45, "f_3": 0.8}

    problem_w_group_sf_3rp, group_sf_3rp = add_group_stom_agg(problem, "group_sf", agg_rps, agg_bounds)

    solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt", seed=67)
    solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    result = solver_group_sf_3rp.solve(group_sf_3rp)
    assert result.success

    fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    for obj in problem.objectives:
        assert np.isclose(fs_group_sf_3rp[obj.symbol], res[obj.symbol], atol=1e-1)

    # f_1 should be the lowest value
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]


@pytest.mark.scalarization
@pytest.mark.group_scalarization
@pytest.mark.slow
def test_add_group_stom_diff():
    """Test that the multiple decision maker stom scalarization function works. Test both differentiable versions."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)
    rps = {
        "DM1": {"f_1": 0.1, "f_2": 0.4, "f_3": 0.8},
        "DM2": {"f_1": 0.1, "f_2": 0.6, "f_3": 0.3},
        "DM3": {"f_1": 0.9, "f_2": 0.3, "f_3": 0.6},
    }
    rps = list(rps.values())
    # max reservations
    agg_bounds = {"f_1": 0.9, "f_2": 0.6, "f_3": 0.8}

    problem_w_group_sf, group_sf_3rp = add_group_stom_diff(problem, "group_sf", rps, agg_bounds)

    # solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt")
    # solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    solver_group_sf = PyomoBonminSolver(problem_w_group_sf)
    result = solver_group_sf.solve(group_sf_3rp)
    assert result.success

    _fs_group_sf_3rp = result.optimal_objectives

    # optimal objective values should be close
    # for obj in problem.objectives:
    #    assert np.isclose(res[obj.symbol], fs_group_sf_3rp[obj.symbol], atol=1e-1)
    # assert np.isclose(fs_group_sf_3rp[obj.symbol], res[obj.symbol], atol=1e-3) nevergrad is bad

    # f_1 should be the lowest value
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_2"]
    assert result.optimal_objectives["f_1"] < result.optimal_objectives["f_3"]

    # TEST add_group_guess_agg_diff

    agg_aspirations = {"f_1": 0.1, "f_2": 0.3, "f_3": 0.3}
    problem_w_group_sf, group_sf_3rp = add_group_stom_agg_diff(problem, "group_sf", agg_aspirations, agg_bounds)

    # solver_options = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt")
    # solver_group_sf_3rp = NevergradGenericSolver(problem_w_group_sf_3rp, solver_options)
    solver_group_sf = PyomoBonminSolver(problem_w_group_sf)
    result = solver_group_sf.solve(group_sf_3rp)
    assert result.success

    # optimal objective values should be close
    # for obj in problem.objectives:
    #    assert np.isclose(res[obj.symbol], fs_group_sf_3rp[obj.symbol], atol=1e-1)
    # assert np.isclose(fs_group_sf_3rp[obj.symbol], res[obj.symbol], atol=1e-3) nevergrad is bad

    # all objective function values of the results should be worse or the same than aggregated aspirations
    assert result.optimal_objectives["f_1"] >= agg_aspirations["f_1"]
    assert result.optimal_objectives["f_2"] >= agg_aspirations["f_2"]
    assert result.optimal_objectives["f_3"] >= agg_aspirations["f_3"]


@pytest.mark.fixme
@pytest.mark.scalarization
@pytest.mark.group_scalarization
def test_add_group_scenario_sf_nondiff_happy_path():
    """Test that the non-differentiable group scenario scalarization functions works as expected."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)

    ref_points = [{"f_1": 0.1, "f_2": 0.2, "f_3": 0.3}, {"f_1": 1.1, "f_2": 1.2, "f_3": 1.3}]
    weights = [{"f_1": 1.0, "f_2": 2.0, "f_3": 3.0}, {"f_1": 0.5, "f_2": 0.4, "f_3": 0.3}]

    eps = 1e-3

    # add nondiff scalarization
    problem_w_sf, target = add_group_scenario_sf_nondiff(
        problem, symbol="ssf_nd", reference_points=ref_points, weights=weights, epsilon=eps
    )

    solver_opts = NevergradGenericOptions(budget=500, num_workers=1, optimizer="NGOpt", seed=67)
    solver = NevergradGenericSolver(problem_w_sf, solver_opts)
    result = solver.solve(target)

    assert result.success

    xs = result.optimal_variables
    # all decision vars on Pareto front ~0.5
    assert all(np.isclose(xs[f"x_{i}"], 0.5, atol=1e-1) for i in range(n_objectives, n_variables + 1))
    # objectives satisfy sum of squares ~1
    total = sum(result.optimal_objectives[obj.symbol] ** 2 for obj in problem_w_sf.objectives)
    assert np.isclose(total, 1.0, atol=1e-1)


@pytest.mark.scalarization
@pytest.mark.group_scalarization
def test_add_group_scenario_sf_diff_happy_path():
    """Test that the differentiable group scenario scalarization functions works as expected."""
    n_variables = 3
    n_objectives = 3
    problem = dtlz2(n_variables, n_objectives)

    ref_points = [{"f_1": 0.1, "f_2": 0.2, "f_3": 0.3}, {"f_1": 1.1, "f_2": 1.2, "f_3": 1.3}]
    weights = [{"f_1": 1.0, "f_2": 2.0, "f_3": 3.0}, {"f_1": 0.5, "f_2": 0.4, "f_3": 0.3}]
    eps = 1e-3

    # diff scalarization
    problem_w_sf, target = add_group_scenario_sf_diff(
        problem, symbol="ssf_d", reference_points=ref_points, weights=weights, epsilon=eps
    )

    sol_options = BonminOptions(tol=1e-6, bonmin_algorithm="B-Hyb")
    solver = PyomoBonminSolver(problem_w_sf, sol_options)
    result = solver.solve(target)

    assert result.success

    xs = result.optimal_variables

    assert all(np.isclose(xs[f"x_{i}"], 0.5, atol=1e-2) for i in range(n_objectives, n_variables + 1))
    total = sum(result.optimal_objectives[obj.symbol] ** 2 for obj in problem_w_sf.objectives)
    assert np.isclose(total, 1.0, atol=1e-2)


@pytest.mark.scalarization
def test_add_desirability_funcs() -> None:
    """Test that the desirability functions are added correctly."""
    problem = dtlz2(n_objectives=3, n_variables=10)

    aspiration = {"f_1": 0.1, "f_2": 0.2, "f_3": 0.3}
    reservation = {"f_1": 0.9, "f_2": 0.3, "f_3": 0.5}
    # Add Harrington type desirability function
    problem_, added_funcs = add_desirability_funcs(
        problem,
        aspiration_levels=aspiration,
        reservation_levels=reservation,
        desirability_func="Harrington",
    )

    assert len(added_funcs) == 3
    obj_names = [obj.symbol for obj in problem.objectives]
    assert all(func[:-2] in obj_names for func in added_funcs), "Desirability functions for all objectives not created"

    inputs = np.random.default_rng().random((100, 10))
    evaluator = SimulatorEvaluator(problem_)
    outs = evaluator.evaluate(inputs)[added_funcs].to_numpy()
    assert np.all(outs <= 0) and np.all(outs >= -1), "Desirability values should be in [-1, 0]"

    problem_, added_funcs = add_desirability_funcs(
        problem,
        aspiration_levels=aspiration,
        reservation_levels=reservation,
        desirability_func="MaoMao",
    )
    assert len(added_funcs) == 3
    obj_names = [obj.symbol for obj in problem.objectives]
    assert all(func[:-2] in obj_names for func in added_funcs), "Desirability functions for all objectives not created"
    inputs = np.random.default_rng().random((100, 10))
    evaluator = SimulatorEvaluator(problem_)
    outs = evaluator.evaluate(inputs)[added_funcs].to_numpy()
    assert np.all(outs <= 0) and np.all(outs >= -1), "Desirability values should be in [-1, 0]"
