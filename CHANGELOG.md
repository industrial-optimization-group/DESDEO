# Changelog

All notable changes to **DESDEO** are documented in this file.

This project follows **Keep a Changelog** and **Semantic Versioning**:

- Keep a Changelog: https://keepachangelog.com/en/1.1.0/
- SemVer: https://semver.org/
- Changelogs are generated using an LLM and curated by a human

## [Unreleased]

### Core logic

#### Added

- Added `solve_grp_subproblem` to `desdeo.gdm`, which builds and solves the Group
  Reference Point (GRP) subproblem in one call and returns a `GRPResult` with the
  GRP, the evaluation scores and the weights of the decision makers. If the
  solver fails, `success` is `False` and no GRP is returned. The reference points
  and their projections must be at least 0.02 away from the current iteration
  point in the objective space scaled to [0, 1].
- Added `evaluate_additive_scores` and `evaluate_symmetric_cones_scores` to
  `desdeo.gdm`, which compute the evaluation scores of any point without a solver.
- Added a `preference_kwargs` argument to `build_grp_subproblem`, e.g., for setting
  the `cone_alpha` of the symmetric cones model.

#### Changed

- `build_grp_subproblem` raises a `ValueError` if the reference point of a decision
  maker, or its projection, is at the current iteration point.

#### Fixed

- Fixed the evaluation scores of the symmetric cones model in
  `desdeo/gdm/grp_subproblem.py`, which could be too low for decision makers other
  than the worst-off in versions 2.8.0 and 2.9.0. The group reference points were
  not affected.
- Fixed solver failures of the symmetric cones model when reference points are close
  to the current iteration point.

---

## [Version template]

### Core logic

#### Added

#### Changed

#### Deprecated

#### Removed

#### Fixed

#### Security

### Web API

#### Added

#### Changed

#### Deprecated

#### Removed

#### Fixed

#### Security

### Web GUI

#### Added

#### Changed

#### Deprecated

#### Removed

#### Fixed

#### Security

---

## [2.9.0] - 10.11.2026

### Highlights

This release adds several evolutionary algorithms (SPEA2, AGE-MOEA-II,
Modified WASF-GA) and `SingleObjectiveConstrainedRankingSelector` for
single-objective constrained problems, and extends CUMULUS with uncertainty
measures and feasibility checks of problem modifications. In the Web GUI, it
fixes a cross-site scripting vulnerability in the math input (mathlive). Some
changes break existing code or change results:

- `Constraint.is_linear` now defaults to `False`, and `is_linear=True` forces
  `is_convex` and `is_twice_differentiable` to `True`. This can change which
  solver is picked for problems that do not state their constraints'
  linearity.
- The CUMULUS endpoints no longer accept `hard_constraints`, and their
  solution lists no longer carry `variable_values`. `CumulusModificationState`
  gains two columns and `CumulusObjectiveConstraintState` loses
  `hard_constraint_ids`, so existing databases need a migration or a rebuild.
- `solver_options` was added to the NAUTILUS and NAUTILI functions ahead of
  existing parameters, so `nautilus_step` and `nautili_step` calls that pass
  `points` or `group_improvement_direction` positionally break.
- Scenario aggregation now raises `ValueError` for a symbol missing from some
  leaf scenarios, and the scenario symbol maps no longer list leaves that do
  not carry an element.
- Results change for STOM with maximized objectives, for `add_asf_nondiff`
  with `reference_in_aug=True`, for CVaR of maximized objectives, and for EA
  runs that hit the clip repair defect.

### Core logic

#### Added

- Added SPEA2 (Zitzler, Laumanns and Thiele 2001): `SPEA2Selector`,
  `SPEA2SelectorOptions`, `spea2_options` and `spea2_mixed_integer_options`. The
  archive size is the selector's `population_size` and the population size is
  the mating tournament's `winner_size`, both 100 in `spea2_options`. On
  constrained problems the strengths and raw fitness use constrained domination,
  which is DESDEO's addition.
- Added AGE-MOEA-II (Panichella 2022): `AGEMOEA2Selector`,
  `AGEMOEA2SelectorOptions`, `agemoea2_options` and
  `agemoea2_mixed_integer_options`. The environmental selection is ported from
  the author's replication package (the code PlatEMO 4.15 ships), follows that
  code where it departs from the 2019 and 2022 papers, and gives the same
  survivors, scores and curvature as the MATLAB code run in Octave. It does not
  round the objectives to 12 decimals as the author's code does.
  `agemoea2_options` starts from a Latin hypercube sample instead of the paper's
  random population. On 3-objective DTLZ4 this reached the whole front on 10 of
  20 seeds, against 4 of 20.
- Added Modified WASF-GA, the evolutionary part of IRA-EMO (Saborido, Ruiz,
  Luque and Miettinen 2019): `ModifiedWASFGASelector`,
  `ModifiedWASFGASelectorOptions`, `modified_wasfga_options` and
  `modified_wasfga_mixed_integer_options`. Parents and offspring are sorted into
  fronts by an achievement scalarizing function with two reference points, an
  aspiration point and a reservation point. They are given as a
  `DesirableRangesOptions` preference with the new method `"Modified WASF-GA"`;
  without a preference they are the ideal and nadir points estimated during the
  run, as in Global WASF-GA. The defaults follow the authors' reference code
  (population and weight vectors 100, 200 generations, `rho` 0.001, a dominance
  tournament). Where DESDEO departs from that code (normalization of the
  reservation ASF, weights for three or more objectives, constraint handling) is
  documented in the class docstring.
- Added `SingleObjectiveConstrainedRankingSelector` with
  `SingleObjectiveConstrainedRankingSelectorOptions`, an environmental
  selection operator for single-objective constrained problems. Besides the
  constrained optimum it records what relaxing the constraints up to given
  thresholds would gain, in five modes: `baseline`, `relaxed`, `joint`,
  `ranking` and `hypervolume`.
- Added MOEA/D (Zhang and Li 2007) and MOEA/D-DE (Li and Zhang 2009), shipped
  disabled: `MOEADSelector` (Tchebycheff, PBI and weighted-sum aggregation),
  `MOEADSelectorOptions`, `moead_scalarize`, the template `template_moead` with
  `TemplateMOEADOptions`, and the factories `moead_options`, `moead_de_options`
  and `moead_mixed_integer_options` are public, but constructing
  `MOEADSelector` raises `NotImplementedError` until the implementation has
  been checked.
- Added HypE (Bader and Zitzler 2011), shipped disabled: `HypESelector`,
  `HypESelectorOptions`, `hype_options` and `hype_mixed_integer_options` are
  public, but constructing `HypESelector` raises `NotImplementedError`.
- Added `comparison` to `TournamentSelection` and
  `TournamentSelectionOptions`. `"dominance"` draws the winner uniformly from
  the members that no other member dominates under constrained domination, and
  ignores the published fitness. Defaults to `"fitness"`, which keeps every
  existing algorithm's behaviour. `RouletteWheelSelectionOptions` accepts only
  `"fitness"`. `scalar_selector_constructor` takes a new optional `problem`
  argument, which a dominance tournament needs and `emo_constructor` passes.
- Added `base_vector` to `DifferentialEvolutionCrossover` and
  `DifferentialEvolutionCrossoverOptions`. `"target"` adds the scaled difference
  to the target itself, `x_i + F * (x_r2 - x_r3)`, as MOEA/D-DE does (Li and
  Zhang 2009). Defaults to `"random"` (DE/rand/1), which gives the same
  offspring as before.
- Added `dominance_matrix`, the pairwise Pareto dominance relation of a
  population, and `constrained_fronts`, non-dominated sorting under the
  constrained domination of Deb et al. (2002), to
  `desdeo.tools.non_dominated_sorting`.
- Exported `Template3Options` and `SMSEMOASelectorOptions` from `desdeo.emo`
  (in `templates` and `selection`), and added `sms_emoa_options` to the
  `__all__` of `desdeo.emo.options.algorithms`.
- Added the serialized templates `spea2`, `spea2_mixed_integer`, `agemoea2`
  and `agemoea2_mixed_integer` to `datasets/emoTemplates`, and the new options
  to `emoOptionsSchema.json`.
- Added `determine_problem_properties` and `determine_function_properties` to
  `desdeo.problem.utils`, also exported from `desdeo.problem`. They derive the
  `is_linear`, `is_convex` and `is_twice_differentiable` flags of a problem's
  analytical functions (objectives, constraints, extra and scalarization
  functions) from their expressions. Linearity and convexity are checked with
  cvxpy's DCP rules. Twice differentiability is ruled out by any `Abs`, `Max`,
  `Min`, `Ceil` or `Floor`, including in referenced functions. The checks are
  conservative: a convex function may be reported as not convex, but not the
  reverse. An equality constraint counts as convex only when it is affine.
  `determine_function_properties` updates one function by symbol and leaves
  the other flags untouched (#610).
- Added `is_heuristic_solver`, exported from `desdeo.tools`, and a `heuristic`
  key on every entry of `available_solvers` (`True` for `scipy_de` and
  `nevergrad`), to mark solvers whose results are not guaranteed optimal
  (#610).
- Added a keyword-only `require_success` to `payoff_table_method`. When it is
  set, a failed solve or a non-finite objective value, e.g. from an unbounded
  objective, raises `ValueError` instead of entering the table. Defaults to
  `False` (#610).
- Added `soft_constraint_violations` to `desdeo.mcdm.cumulus`. It returns how
  much each soft constraint was relaxed in a `SolverResults`, by reading the
  slack variables that `add_soft_constraint` adds (#610).
- Added a `solver_options` parameter to `nautilus_init`, `nautilus_step`,
  `nautili_init`, `nautili_step`, `nautili_all_steps`, NAUTILI's
  `solve_reachable_bounds` and NAUTILUS's `solve_reachable_solution`. As in the
  other methods, the options are passed to `solver` and ignored when `solver`
  is `None`. Defaults to `None` (#589).
- Added a `scenario_model` parameter to CUMULUS's `generate_starting_point`.
  When it is given, the worst-case epigraph variables in the starting point are
  tightened to the true worst case over the leaf scenarios, as
  `solve_sub_problems` already does. Defaults to `None` (#589).
- Added the how-to guide "How to add a solution description to a problem"
  (`docs/howtoguides/solution_descriptions.md`), which explains how to define a
  `SolutionDescriptionMetaData` and attach it to a problem. The web-GUI guide
  now links to it (#619).

#### Changed

- `Constraint.is_linear` now defaults to `False` instead of `True`, so a
  constraint is no longer assumed linear unless it says so. This can change
  which solver `guess_best_solver` picks for problems whose constraints do not
  state their linearity (#610).
- Setting `is_linear=True` on an `Objective`, `Constraint`, `ExtraFunction` or
  `ScalarizationFunction` now also sets `is_convex` and
  `is_twice_differentiable` to `True`, whatever they were given as (#610).
- An element of a problem may now reference earlier elements of its own kind:
  an objective an earlier objective, an extra function, scalarization function
  or constraint an earlier one of the same kind. This works in
  `PolarsEvaluator`, `SympyEvaluator`, `CVXPYEvaluator` and
  `GurobipyEvaluator`. Kinds are evaluated in the order extra functions,
  objectives, scalarization functions, constraints. A constraint may therefore
  reference a scalarization function, but nothing may reference a constraint
  (#589).
- `SympyEvaluator` now raises `SympyEvaluatorError` when an expression still
  contains a symbol after substitution, typically a reference to an element
  declared later. Previously such an expression was silently compiled into a
  function that did not return a number. A scalarization function that
  references a constraint is now rejected too (#589).
- `build_combined_scenario_problem` now combines elements in the order they
  are declared, and the kinds in evaluation order. Previously the order was not
  deterministic. A per-leaf element may reference earlier per-leaf elements of
  its own kind. `ScenarioModel` keeps the declaration order of the scenario
  tree, which sets the order of the leaf scenarios (#589).
- The symbol maps returned by `build_combined_scenario_problem` and
  `build_scenario_symbol_maps` no longer list a leaf that does not carry an
  element. Previously such a leaf was mapped to the original symbol.
  `build_scenario_symbol_maps` now collects symbols from the leaf scenario
  problems, so elements introduced only by a scenario are included (#589).
- `add_expected_value`, `add_conditional_value_at_risk`,
  `add_worst_case_robust`, `add_single_objective_worst_case_regret` and
  `add_weighted_scenarios` now raise `ValueError` when the aggregated symbol is
  not defined in every leaf scenario. Previously they aggregated over the subset
  of scenarios that defined it. They also raise `ValueError` when an aggregated
  constraint references an element that is evaluated after the aggregate
  (#589).
- CUMULUS's `generate_starting_point` now uses an augmentation coefficient
  `rho` of 0.01 unless `scalarization_options` sets one. Previously the
  scalarization's default of 1e-6 was used, so starting points may differ
  (#589).
- CUMULUS now warns when worst-case epigraph variables cannot be tightened
  (no constraint values in the solver results, or no per-leaf bound
  constraint), and when a `_t_` variable does not match a known epigraph name.
  Tightening now works for any aggregate prefix (#589).
- The violation objective added by `add_soft_constraint` is now flagged as
  linear, convex and twice differentiable, with `ideal` 0 and a placeholder
  `nadir` of 1. CUMULUS raises the nadir to the minimum total violation once
  that is known, so the scalarizations are scaled over the actual range. This
  also lets Ipopt solve soft-constrained smooth problems, which it refused
  before (#610).
- CUMULUS solutions computed with soft constraints no longer include the
  internal violation objective in `optimal_objectives`. Its slack variables
  are still in `optimal_variables` (#610).
- `CVXPYSolver`, `ScipyMinimizeSolver` and `ScipyDeSolver` now accept
  `options=None` and fall back to their default options (#589).
- `template2` now raises `TypeError` unless its selector publishes the fitness
  that the mating selection picks parents by, that is, unless it derives from
  `_FitnessPublishingSelector` (IBEA, NSGA-II, SPEA2, AGE-MOEA-II, Modified
  WASF-GA and `SingleObjectiveConstrainedRankingSelector`). All shipped
  configurations satisfy this.
- `IBEASelector` and `NSGA2Selector` now share their message handling with the
  new selectors. Final populations are bit-identical to before. The
  `selected_individuals` of IBEA's `STATE` message are now always row
  positions in parents and offspring; before, the indicator branch gave a
  boolean mask, taken over the feasible solutions only on constrained problems.
  `IBEASelector` now accepts only polars DataFrames; its list path did not work
  before either.
- `SimulatorEvaluator` now builds its `PolarsEvaluator` once and reuses it,
  instead of parsing every function of the problem on every call, and
  `PolarsEvaluator` selects the variables in one operation when the problem has
  no tensor variables. Evaluating one solution at a time is faster (1.85 to
  1.48 ms on DTLZ2, 6.0 to 4.1 ms on a 30-variable LZ09 problem); outputs are
  unchanged.

#### Fixed

- Fixed NAUTILUS and NAUTILI ignoring solver options (#589).
- Fixed `CVXPYEvaluator` raising `AttributeError` for a scalar variable with
  only a lower or only an upper bound. It used `cp.inf`, which does not exist
  (#613).
- Fixed `add_conditional_value_at_risk` being unbounded for maximized
  objectives. For maximized objectives, CVaR now penalizes the lower tail
  (`z_s >= eta - f_s`, CVaR = `eta - 1/(1-alpha) * sum p_s z_s`) and stays
  maximized. Non-objective elements keep the minimization form (#613).
- Fixed `add_stom_sf_diff` and `add_stom_sf_nondiff` dividing the augmentation
  term by the uncorrected reference point. For maximized objectives this gave
  wrong, possibly negative, augmentation weights, which could select a weakly
  Pareto optimal solution. Results for problems with maximized objectives may
  change (#613).
- Fixed `add_asf_nondiff` with `reference_in_aug=True` appending a literal "1"
  to the reference value of each minimized objective in the augmentation term
  (10 became 101). Results with this option change (#613).
- Fixed `build_combined_scenario_problem` giving variables added only through
  scenario pools a single symbol shared by all leaves that carry them, and
  leaving them out of `symbol_maps["variables"]`. They are now renamed per leaf
  under the same `anticipation_stop` rules as base problem variables (#613).
- Fixed `Extract` and `Exclude` in the polars evaluator returning list-typed
  columns for one-dimensional tensors. They now return fixed-shape arrays, as
  a plain tensor reference does, so arithmetic that mixes them with other
  tensors works (#610).
- Fixed clip repair (`desdeo.tools.utils.repair`, used by `ClipRepairOptions`)
  transposing the offspring whenever there were as many offspring as decision
  variables, e.g. 100 solutions on a 100-variable problem, and pairing a
  variable with another variable's bounds when the bounds dictionaries listed
  the variables in a different order than the offspring columns. Runs that hit
  either case give different results now.
- Fixed `IBEASelector` with a population seeded with fewer solutions than
  `population_size`, as in the later rounds of interactive SCORE bands
  sessions. It returned the short population unchanged without a fitness, so
  the mating tournament raised "The fitness is not set". It now keeps parents
  and offspring until the population is full.
- Fixed `plot_score` drawing every SCORE band nearly black: the colors were
  written as `rgba()` with matplotlib's 0 to 1 fractions, which Plotly reads on
  a 0 to 255 scale.

### Web API

#### Added

- Added `POST /session/activate` with `ActivateSessionRequest`
  (`session_id`, default `None`). It makes one of the user's own interactive
  sessions the active one, or clears the active session when `session_id` is
  `None`, and returns the session's `InteractiveSessionInfo` or `null`.
  Analysts and admins cannot activate other users' sessions; such a request
  gets 404 (#625).
- Added `active_session_id` to `UserPublic` (returned by `GET /user_info`),
  default `None` (#625).
- Added `GET /method/cumulus/scenario-availability`, which returns a
  `CumulusScenarioAvailabilityResponse` (`available`, `base_problem_id`,
  `scenario_model_id`, `objective_symbols`, `applied_measures`). It tells
  whether a problem, or the problem it was combined from, has a scenario
  model, and which uncertainty measures are already applied (#610).
- Added `POST /method/cumulus/apply-scenario-measures`. It takes a
  `CumulusInitializationRequest` with non-empty `uncertainty_measures`,
  always builds a new combined scenario problem from the base problem, and
  starts CUMULUS on it, even when CUMULUS has already been initialized. It
  returns a `CumulusInitializationResponse` (#610).
- Added `GET /method/cumulus/objective-constraint`, which returns the soft
  objective constraints in effect as a
  `CumulusActiveObjectiveConstraintsResponse` (a list of
  `CumulusObjectiveConstraintInfo`: `name`, `symbol`, `cons_type`, `func`)
  (#610).
- Added `current_solution_feasible` (default `True`) and `problem_deleted`
  (default `False`) to `CumulusModificationResponse` and
  `CumulusModificationState`, returned by `POST /method/cumulus/modify-problem`
  and `GET /method/cumulus/modify-problem/status/{state_id}` (#610).
- Added `SolutionReferenceResponseLite`, which is `SolutionReferenceResponse`
  without `variable_values` (#610).
- `POST /method/cumulus/solve` now warns which soft objective constraints
  could not be met and by how much they were relaxed (#610).

#### Changed

- The saved solutions returned by the NIMBUS, XNIMBUS and CUMULUS endpoints
  now contain only those saved in the user's active session. A save belongs to
  the session of the state that saved it, or else of the state it came from.
  Previously all of the user's saves for the problem were listed (#625).
- `POST /solution-description/get` now describes saved CUMULUS solutions
  (`CumulusSaveState`) in the same way as saved NIMBUS solutions; previously it
  returned `available=false`. For both, the saved objective values are now
  available to the description along with the variables, and
  `solution.solution_index` selects the saved solution. Previously the first
  one was always used (#619).
- `POST /method/cumulus/modify-problem` now checks in the background that the
  modified problem is feasible and bounded, and discards it otherwise. It
  first looks for a current solution that satisfies the changed constraints,
  then tries one solve that minimizes the violation of the changed
  constraints, then runs the payoff table with `require_success=True`. A
  modification that fails, or whose checks cannot be completed, has its
  problem deleted, and the status endpoint reports `problem_deleted` and the
  reason in `error`. The checks are conservative. With a heuristic solver, any
  positive violation, or any variable without finite bounds, gets the
  modification rejected. Changing variables, constants, objectives or extra
  functions of a problem with simulator or surrogate constraints is always
  rejected. The modified problem stays `is_temporary` until it passes.
  Previously, a payoff table failure was only reported in `error` and the
  problem was kept (#610).
- Objective constraints in CUMULUS are now only soft. Hard bounds go through
  `POST /method/cumulus/modify-problem`.
  `POST /method/cumulus/objective-constraint` no longer takes
  `hard_constraints`. `hard_constraint_ids` is removed from
  `CumulusObjectiveConstraintRequest`, `CumulusObjectiveConstraintResponse`,
  `CumulusInitializationResponse` and `CumulusObjectiveConstraintState`
  (#610).
- The `current_solutions`, `saved_solutions` and `all_solutions` lists of the
  CUMULUS responses (`CumulusClassificationResponse`,
  `CumulusInitializationResponse`, `CumulusIntermediateSolutionResponse`, and
  `saved_solutions` and `all_solutions` of `CumulusFinalizeResponse`) are now
  `SolutionReferenceResponseLite` and no longer carry `variable_values`. This
  keeps responses small. `CumulusFinalizeResponse.final_solution` still
  carries them (#610).
- Constraints sent to `POST /method/cumulus/objective-constraint` or added
  through `ProblemModification` that state none of `is_linear`, `is_convex`
  and `is_twice_differentiable` now get those flags derived from their
  expression, against the problem they are added to. Before, they all
  defaulted to `False`, which could push the whole problem onto a
  non-differentiable solver. Flags stated in the request are kept (#610).
- The Cumulonimbus failure warning of `POST /method/cumulus/solve` now
  explains that the reference point keeps some objectives from getting worse
  (#610).

#### Fixed

- Fixed `POST /method/cumulus/get-or-initialize` returning the saved solutions
  as the current ones when the latest CUMULUS state was a save (#610).
- Fixed deleting a session that is its owner's active session leaving a
  dangling `active_session_id`; the active session is now cleared (#625).
- Fixed `ScenarioModelDB` round-trips scrambling scenario pools: indices into
  pools that mix scalar and tensor constants or variables now resolve to the
  same elements after reload, and pool relationships are loaded in insertion
  order (#613).

### Web GUI

#### Added

- Added the "Add uncertainty measures" action to the CUMULUS menu. It is
  enabled when the problem has scenarios, and builds or rebuilds the combined
  scenario problem with a new set of measures at any point in the method. The
  measures already applied are preselected (#610).
- Added a `required` option to the input dialog, which disables confirming a
  blank value. Saving a CUMULUS solution now requires a name (#610).

#### Changed

- Selecting a session (or "None") on the Sessions page now activates it in the
  backend, so methods resume and record their states in it. Previously only a
  browser-side store changed. Creating a session for oneself also selects it,
  and only one's own sessions can be selected (#625).
- The CUMULUS objective constraint dialog now offers only soft `<=0` and `=0`
  constraints. The hard options are gone. The dialog opens on the constraints
  in effect, loaded from the backend, and applying an empty list clears them
  (#610).
- CUMULUS error and warning alerts no longer disappear after five seconds.
  Alerts now have a close button whenever closing has an effect, and keep the
  line breaks of their message (#610).
- Updated `sveltekit-superforms` to 3.1.0 and `formsnap` to 2.1.0, which need
  Svelte 5.57 or later, and the patch and minor versions of the other
  dependencies. `webui/package-lock.json` is in sync with `package.json` again,
  so `npm ci` works.

#### Removed

- Removed the inactive "Modify problem" item from the CUMULUS menu (#610).

#### Fixed

- Fixed the problems page hiding problems shared with non-analyst users
  through a group. The owner filter now applies only to analysts and admins
  (#613).
- Fixed the validated text box in the preferences sidebar overwriting the
  value while it was being typed with the parent's formatted echo (e.g. `2`
  becoming `2.00`) (#610).

#### Security

- Updated `mathlive` to 0.110.0, which fixes a cross-site scripting
  vulnerability: LaTeX text-mode content (`\text{}`, `\mbox{}`) was inserted
  into the rendered HTML and MathML without escaping, so input such as
  `\text{<img src=x onerror=...>}` could run JavaScript. mathlive now brings
  its own `@cortex-js/compute-engine` 0.58.0; the web GUI's own use of the
  compute engine stays on 0.30.2.

---

## [2.8.0] - 13.10.2026

### Highlights

This release fixes two defects that users should be aware of. The infix parser
grouped chains of mixed operators wrongly, so `a / b * c` was parsed as
`a / (b * c)`. This affects every function given as a string, so problems
defined with such expressions may evaluate differently after upgrading. In the
Web API, a decision maker could use another user's interactive session or
parent state by passing its id; this is now refused.

### Core logic

#### Added

- Added `DifferentialEvolutionCrossover` (DE/rand/1/bin, Storn and Price 1997)
  and `ParentCentricCrossover` (PCX, Deb, Anand and Joshi 2002), with
  `DifferentialEvolutionCrossoverOptions` and `ParentCentricCrossoverOptions`,
  and the `SCALING_FACTOR`, `SIGMA_ZETA` and `SIGMA_ETA` crossover message
  topics. Both recombine more than two parents and take their step size from the
  population.
- Added `UniformCrossover` and `UniformCrossoverOptions`, a discrete crossover
  for continuous problems in which every decision variable is inherited whole
  from one parent or the other, with `pair_xover_probability` and
  `uniform_xover_probability` parameters.
- Added `swap_uncrossed_variables` to simulated binary crossover, which
  exchanges the variables not selected for crossover between the two offspring,
  to reproduce jMetal (Java). Defaults to `False`.
- Added `uniform_xover_probability` to the bounded exponential crossover, the
  same uniform-crossover component simulated binary crossover already has.
  Defaults to 0.0, which reproduces the previous offspring exactly.
- Added an `include_perturbed` keyword to `rpm_solve_solutions`. When `False`,
  only the solution for the given reference point is computed and returned,
  without the k solutions for the perturbed reference points. Defaults to
  `True`.
- Added the D-PHI and PHI+ unary indicators to `desdeo/tools/indicators_unary.py`
  (`d_phi_indicator`, `d_phi_batch`, `phi_plus_indicator`, `phi_plus_batch`,
  `desirability_values`, and the `DPhiIndicators` and `PhiPlusIndicator`
  result models) (#595).
- Added `desdeo/gdm/grp_subproblem.py` for aggregating the reference points of a
  group fairly in NAUTILI: `build_grp_subproblem` assembles the Group Reference
  Point subproblem from a local preference model
  (`additive_preference_constraints` or
  `symmetric_cones_preference_constraints`) and a max-min fairness model
  (`maxmin_fairness_constraints`, `maxmin_fairness_objective`). All are exported
  from `desdeo.gdm` (#572).
- Added a `cluster_extremes` field to `SCOREBandsResult`, which reports the
  minimum and maximum value attained by the solutions of each cluster, as
  opposed to the limits of the band drawn from the cluster.
- Added the test problems `re31` (two bar truss), `re32` (welded beam), `re33`
  (disc brake) and `re42` (conceptual marine design), and exported them, along
  with `re34`, `re37`, `re41` and `re61`, from `desdeo.problem.testproblems`.
- Added the General Aviation Aircraft product family design problem, `gaa`
  (`gaa_problem.py`): ten objectives, 27 continuous variables and a single
  aggregated constraint, with coefficients checked bit for bit against the MOEA
  Framework implementation.
- Added the microalloyed steel design problem of Saini et al. (2023),
  `metallurgical_application` (`metallurgical_application_problem.py`). Four
  objectives come from surrogate models that are trained on first use and
  cached; the datasets are read from the repository or downloaded from GitHub.
- Added `forest_problem_income_carbon_habitat` (`forest_problem.py`), the
  discrete forest management problem with income, carbon storage and habitat
  suitability objectives used in R-XIMO and INFRINGER, with its dataset
  `datasets/forest_income_carbon_habitat.csv`. `non_dominated_only=True` keeps
  only the 1247 non-dominated rows of the 1728.

#### Changed

- Subscribers now register themselves with their publisher once they have been
  constructed, through a metaclass that calls the new `Subscriber.__post_init__`.
  The EA factories in `EAs.py` and `emo_constructor` no longer subscribe the
  components by hand. `Publisher.subscribe` and `Publisher.register_topics` are
  now idempotent, so existing code that still subscribes explicitly does not
  receive each message twice.
- `RVEASelector` now uses the provisional ideal point, when one is given, until
  the population has a feasible solution, and only then builds the ideal point
  from feasible solutions.
- `RVEASelector` now adapts its reference vectors periodically under the
  function evaluation based strategy, instead of only once.
- `CompositeTerminator` now forwards messages to its children and exposes their
  topics, so that a limit inside a composite counts. Children the publisher
  already delivers to are skipped.
- Renamed `MaxTimeTerminatorOptions.max_time` to `max_time_in_seconds`, to match
  the `MaxTimeTerminator` constructor.
- `dmitry_forest_problem_disc` now removes duplicate objective vectors, and its
  objectives carry full names and units.
- Documented that `r2_indicator` returns the utility form of R2 (higher is
  better, always negative), the negation of the distance form reported by
  PlatEMO and jMetal, and pinned the relationship with tests.
- The MCWB problem module docstring now names its source, Kenny, Ray and Singh
  (EMO 2025), and the authors' reference implementation.

#### Fixed

- Fixed the infix parser grouping mixed operator chains to the right: when the
  operator changed mid-chain, the rest of the chain became the right operand,
  so `a / b * c` parsed as `a / (b * c)`. Chains are now folded from the left.
  Chains of a single operator and parenthesized expressions were not affected.
- Fixed the six MCWB welded beam problems (`mcwb_*_problem`): the parser defect
  inverted their polar moment, which silenced the shear-stress constraint and
  made the tapered deflection NaN, and the formulations had drifted from the
  authors' code (extra and missing constraints, a lost factor of twelve in the
  tapered inertia, a wrong channel bound, mixed units in the Ragsdell variant).
  Every objective and constraint now agrees with the reference implementation
  to machine precision.
- Fixed `RVEASelector` crashing on a generation with no feasible member, since
  the ideal point was updated from an empty selection.
- Fixed the decomposition-based selectors raising `TypeError` on construction
  when `ReferenceVectorOptions` had `non_preferred_solutions` set: the
  `norm_order` argument of `interactive_adapt_2` was passed as `ord`.
- Fixed adaptive IBEA dividing by zero when the population collapses onto one
  objective vector. `IBEASelector` now falls back to the configured kappa when
  the adaptive scale is zero; runs that completed before are unchanged.
- Fixed `terminator_constructor` for composite, external check and maximum time
  terminators, none of which could previously be built from options.
- Fixed the verbose state messages of the EMO evaluator, generators and
  selectors emitting a polars `DeprecationWarning` on every message, by using
  `DataFrame.hstack` instead of `pl.concat(how="horizontal")`.
- Fixed `plot_score` using `matplotlib.cm.get_cmap`, which was removed in recent
  matplotlib versions.

### Web API

#### Added

- Added `include_perturbed` to `RPMSolveRequest`, passed on to
  `rpm_solve_solutions`, so that the reference point method endpoint can return
  a single solution. Defaults to `True`.

#### Fixed

- Fixed the reference point method router not persisting its states. It now
  creates them with `StateDB.create`, links them to their parent state, and
  stores the preference in `RPMState`.

#### Security

- Fixed `SessionContextGuard` accepting other users' interactive sessions and
  parent states. `fetch_interactive_session` now checks that the session belongs
  to the user, and `fetch_parent_state` only accepts a state in one of the
  user's own sessions or, for a state outside any session, a state of a problem
  the user may access. Analysts and admins are unaffected. A state the user may
  not access is reported as not found.

### Documentation

#### Added

- Added a how-to guide on solving problems with the web GUI on a local machine
  (`docs/howtoguides/webui_solving_problems.md`) (#579).
- Added a how-to guide on solving the RE problems
  (`docs/howtoguides/re_problems.ipynb`).
- Replaced the NAUTILI how-to guide with an executable notebook
  (`docs/howtoguides/nautili.ipynb`) (#572).

#### Changed

- Updated the guide on using uv with conda (#579).
- The installation guide now clones the repository over HTTPS instead of SSH.
- Moved the solver check in the OpenShift deployment guide after the API
  deployment has rolled out (#576, #577).
- Listed D-PHI and PHI+ in the features page, and updated the crossover
  explanation notebook for the new operators.
- Fixed typos throughout the documentation (#588).
- Re-executed the cached EA how-to notebooks so that they no longer show the
  polars deprecation warnings.

### Tooling, CI, and deployment

#### Added

- Added command line options to `run_fullstack.py`: `--host`, `--port`,
  `--frontend-port`, `--no-open`, `--no-reload` and `--log-level`.

#### Changed

- `run_fullstack.py` now locates `npm` on `PATH`, so it also works on Windows,
  and reports when it cannot be found (#579).
- Reformatted `pyproject.toml` to two-space indentation and updated the lock
  file.

---

## [2.7.0] - 25.8.2026

### Highlights

This release completes the support for scenario-based optimization that was
started in 2.5.0. A scenario describes what the problem might look like in one
plausible future, and a `ScenarioModel` collects such scenarios, the tree
describing how they follow one another, and their probabilities. Scenario
problems can now be solved interactively: CUMULUS (#550) is a classification
based method built for them, and it is available through the core logic, the
Web API and the Web GUI. It comes with soft constraints, worst case regret and
the stochastic and robust aggregations needed to reduce a scenario problem to
one a solver can handle.

Scenarios are explained in the documentation at
https://desdeo.readthedocs.io/en/latest/explanation/scenarios/, which walks
through building a `ScenarioModel` and solving it. The same material is
available as a notebook in `notebooks/scenarios.ipynb`.

### Core logic

#### Added

- Added the CUMULUS method (`desdeo/mcdm/cumulus.py`): a classification-based
  interactive method for scenario-based problems, with
  `generate_starting_point`, `infer_classifications`, `solve_sub_problems`,
  `solve_intermediate_solutions`, the `CumulusScalarization` enum and
  `CumulusError` (#550).
- Added `add_cumulonimbus_diff` and `add_asf_partial_nondiff` to
  `desdeo/tools/partial_scalarization.py`, and
  `add_single_objective_worst_case_regret` to `desdeo/tools/robust.py` (#550).
- Added `add_soft_constraint` to `desdeo/problem/utils.py`, which turns a
  constraint into a soft one by introducing a slack variable, and rejects
  symbols already present in the problem (#550).
- Added `build_scenario_symbol_maps`, `resolve_elem` and
  `append_aggregated_elem` to `desdeo/tools/scenarios.py`, which derive the
  per-symbol pool metadata that the stochastic and robust aggregations need
  from an already built combined scenario problem (#550).
- Added `Problem.get_symbol_type_map`, which maps every named symbol to the
  `Problem` field it belongs to.
- Added SMS-EMOA: `SMSEMOASelector` (`desdeo/emo/operators/selection.py`),
  `SMSEMOASelectorOptions`, and the `sms_emoa_options` and
  `sms_emoa_mixed_integer_options` presets. Hypervolume contributions are
  computed with moocore (#556).
- Added `template3` (`desdeo/emo/methods/templates.py`) and `Template3Options`,
  a steady-state loop that produces one offspring per iteration, which SMS-EMOA
  follows.
- Added XLEMOO: the `LearningModeOperator`
  (`desdeo/emo/operators/learning_mode.py`), the `template_xlemoo` loop that
  alternates Darwinian and Learning phases, `TemplateXLEMOOOptions`, and the
  `xlemoo_options` preset. The scalarization used with a reference point is
  selected through the `XLEMOO_SCALARIZATIONS` dispatch table (ASF, STOM and
  GUESS, differentiable and non-differentiable).
- Added the `desdeo/explanations` package with `rules.py`: rule extraction from
  a trained rule classifier (`extract_skoped_rules`), sampling from rules
  (`instantiate_from_rules`, `instantiate_from_ruleset`), bound parsing
  (`parse_rules_to_variable_bounds`, `complete_bounds_from_population`) and
  reporting (`format_rule_summary`, `format_rule_table`). Sampling accepts an
  optional NumPy generator for reproducibility.
- Added `ElitistSelection` (`desdeo/emo/operators/scalar_selection.py`) and
  `ElitistSelectionOptions`: keeps the top `winner_size` individuals by a single
  output column.
- Added Riesz s-energy reference vector generation, `create_s_energy` in
  `desdeo/tools/reference_vectors.py`. `ReferenceVectorOptions` already accepted
  `creation_type="s_energy"` but the selector raised `NotImplementedError`. The
  design is delegated to pymoo, cached on (objectives, vectors, seed), and
  `_ensure_axis_vectors` guarantees that every axis direction is present. Unlike
  the simplex lattice, this honours the requested number of vectors exactly, so
  the population size of a decomposition-based algorithm is no longer rounded
  down to the nearest binomial count.
- Added `CompositeCrossover` and `CompositeCrossoverOptions`, which apply a list
  of crossover operators.
- Added a bounded (truncated) variant of simulated binary crossover, selected
  with the `truncated` flag, and a `uniform_xover_probability` parameter that
  applies uniform crossover to the variables already selected for crossover.
- Added `pair_xover_probability` to simulated binary crossover: the per-pair
  probability `p_c` reported in the literature, separate from the per-variable
  probability of Deb and Agrawal.
- Added constraint handling to the NSGA-II and IBEA selectors. NSGA-II uses the
  constrained domination of Deb, Pratap, Agarwal and Meyarivan (2002), IBEA uses
  feasibility-first, mirroring `NSGA3Selector`. Added the shared
  `total_constraint_violation` helper.
- Added a `distance_p` argument to `distance_indicators`, separating the order
  of the generalized mean used for averaging from the point-to-point metric.
- Added `project_solution` (`desdeo/tools/project_solution.py`), which projects a
  solution onto the Pareto front to test for optimality.
- Added an optional `seed` field to the generator options, for using a generator
  seed that differs from the template seed.
- Added the test problems CTP1 to CTP8 (`ctp_problems.py`), car side impact
  (`car_side_impact_problem.py`), water management
  (`water_management_problem.py`), vehicle crashworthiness
  (`vehicle_crashworthiness_problem.py`) and
  `summer_cabin_battery_robust_ev_problem`, with tests.
- Added the wrapper functions `re21`, `re34`, `re37`, `re41` and `re61` to
  `re_problem.py` for test problems already implemented elsewhere.
- Added `desdeo/emo/options/generate_templates.py`, which regenerates the
  serialized option templates under `datasets/emoTemplates`, together with the
  new `emoOptionsSchema.json`, `xlemoo.json` and mixed-integer templates for
  IBEA, NSGA-III and RVEA.

#### Changed

- Renamed the method-specific exports of `desdeo.mcdm` to carry a method prefix:
  `generate_starting_point`, `infer_classifications`, `solve_sub_problems` and
  `solve_intermediate_solutions` are now `nimbus_*`, alongside the new
  `cumulus_*` counterparts. Importing the unprefixed names from `desdeo.mcdm`
  no longer works; importing them from `desdeo.mcdm.nimbus` still does (#550).
- `TournamentSelection` no longer uses its seed as the switch between the
  deterministic and the stochastic selection rule. `seed` now only seeds and
  defaults to 0, and the new `stochastic` flag chooses the rule.
  `RouletteWheelSelectionOptions` sets it. Every options-built algorithm now
  reproduces from `template.seed` alone; NSGA-II and IBEA previously could not.
  Callers that passed a seed to obtain roulette-wheel behaviour need
  `stochastic=True`.
- The per-variable crossover probability of simulated binary crossover now
  defaults to 0.5 instead of 1.0, following Deb and Agrawal (1995). The
  algorithm factories put the per-pair `p_c` in `pair_xover_probability`.
- `nsga2_options` and `ibea_options` now use `mutation_probability=None`
  (1/n_variables) rather than a hardcoded 0.01, which was only equivalent for a
  100-variable problem. `nsga2_options` uses `ClipRepair`, as Deb's reference
  code clamps offspring onto the variable bounds.
- `ClipRepair` is now the default repair operator in the algorithm presets that
  solve continuous problems, and it fills NaN values with the midpoint of the
  variable bounds. The bounded exponential crossover operator is known to
  produce NaN values. The repair implementation now operates on NumPy arrays.
- NSGA-II now publishes `SELECTED_FITNESS` as higher-is-better. Everything
  downstream reads it that way: the mating tournament takes an argmax, and
  roulette-wheel selection treats it as a positive weight. The published value
  is reflected about the worst attainable value, which preserves the ordering
  and keeps every value strictly positive. On DTLZ2 (m=3, n=12) at 20000
  evaluations, the median IGD+ over 5 seeds improves from 0.0437 to 0.0393.
- `max_generations` in the mutation options is now optional and defaults to the
  budget reported by the terminator, so the decay schedule cannot disagree with
  the termination criterion.
- `EMOEvaluator` now builds its backing `SimulatorEvaluator` once in
  `__init__` instead of constructing a new one on every `evaluate` call. For a
  problem with surrogate objectives, that construction reloads every surrogate
  from disk. Measured on a 2000-evaluation NSGA-III run against three 124 MB
  surrogates: 9.47 s before, 2.99 s after.
- `LHSGenerator` now seeds `scipy.stats.qmc.LatinHypercube` through a NumPy
  generator.
- `BaseTerminator` no longer subscribes to the generator's evaluation counts,
  which were counted twice for the initial population.
- The default scale of the bounded exponential crossover changed from 1.0 to
  0.1. Blend-alpha crossover gained `repeats` and `sample_each_component`
  parameters, and the crossover probability was removed from local crossover.
- `distance_indicators` now documents and computes `igd_p` and `gd_p` as the
  generalized (power) mean of order p, matching moocore and Schuetze et al.
  These coincide with `igd` and `gd` when p equals 1.
- `fast_non_dominated_sort_indices` returns `list[list[int]]` instead of
  `list[np.ndarray]`.
- The gurobipy result parser now inspects the model status before reading any
  values, and returns an unsuccessful `SolverResults` with NaN entries when the
  model is infeasible, unbounded or otherwise not solved to optimality.
- `set_initial_guess` (SciPy interface) now handles variables with only one
  bound defined, or neither, instead of failing on the missing bound.
- The unbounded `_alpha` variable in the differentiable group scalarizations is
  now declared with `lowerbound=None` and `upperbound=None` instead of infinite
  bounds.
- Renamed `mixed_variable_dimenrions_problem.py` to
  `mixed_variable_dimensions_problem.py`.
- Cleaned up the selection module: added missing docstrings, removed leftover
  prints, renamed uppercase variables and named magic values.
- The docstring return types of `Problem.get_ideal_point` and
  `Problem.get_nadir_point` no longer claim the result can be `None`.

#### Removed

- Removed `ASFSelector` and `ASFSelectorOptions`, superseded by the more general
  `ElitistSelection`, which ranks by any single output column rather than an
  achievement scalarizing function specifically.

#### Fixed

- Fixed RVEA selecting the last individual of the population for every reference
  vector with no associated solution. `_rvea_selection` left the running best
  index at -1 and wrote `selection[-1] = True`. Empty reference vectors become
  more common as the number of objectives grows. The constrained selector had
  the same defect in its fallback branch, which tracks the least infeasible
  solution, and constrained runs meet it constantly.
- Fixed the NSGA-II crowding distance raising `ZeroDivisionError` on a constant
  objective column. Numba does not return infinity for that division the way
  NumPy does, so the run died. Constant columns are now skipped, which also
  stops two arbitrary solutions from being awarded an infinite crowding
  distance.
- Fixed `NSGA3Selector` selecting an empty population when the number of
  reference vectors exceeds the population size, for example with multiple
  preferred solutions, which crashed the next generation. All available
  solutions are now kept when the combined population is smaller than the
  number of survivors.
- Fixed tensor constants not being updated correctly across scenarios (#573).
- Fixed bounded polynomial mutation producing NaN for variables whose bounds
  coincide, and fixed the population being transposed when it has as many
  individuals as decision variables, by stating `orient="row"` on every
  `pl.from_numpy` in the mutation module.
- Fixed a type check in `GurobipyEvaluator` that tested `gp.GenExpr` against
  `int` instead of testing the expression against `gp.GenExpr`, so
  general expressions were never rejected.
- Fixed the crossover operators to work with SMS-EMOA.
- Fixed the blend-alpha crossover operator.

### Web API

#### Added

- Added the CUMULUS router (`desdeo/api/routers/cumulus.py`, prefix
  `/method/cumulus`) with the endpoints `/solve`, `/initialize`,
  `/get-or-initialize`, `/save`, `/delete_save`, `/intermediate`,
  `/objective-constraint`, `/modify-problem`, `/modify-problem/status/{state_id}`
  and `/finalize` (#550).
- Added the CUMULUS request, response and state models
  (`desdeo/api/models/cumulus.py`) and the state kinds `cumulus.solve_candidates`,
  `cumulus.save_solutions`, `cumulus.initialize`, `cumulus.final`,
  `cumulus.modify` and `cumulus.objective_constraint` (#550).
- Added `ProblemModification`, `SoftConstraintSpec` and `UncertaintyMeasureSpec`
  models, and `apply_problem_modifications` in `routers/utils.py`, which applies
  soft constraints and uncertainty measures to a problem (#550).
- Added the solution description router
  (`desdeo/api/routers/solution_description.py`) with `/get` and
  `/update_metadata`, backed by the new `SolutionDescriptionMetaData` problem
  metadata model and its `DescriptionPart` entries. A part is either literal
  text, a symbol looked up from the solver results, or a MathJSON expression
  evaluated against them (#550).
- Added `validate_description_parts` in `routers/solution_description.py`, which
  checks a description template on its own, so callers other than
  `/update_metadata` can validate one (#578).
- Added `get_solver_results_at` and `copy_problem_metadata` to
  `routers/utils.py`.
- Added `desdeo/api/db_init_gdm.py` and `desdeo/api/db_init_summer_cabin.py`,
  which initialize a database for group decision making and for the summer cabin
  EV problem with its solution description metadata.
- Added `desdeo/api/tests/test_routes.py` and
  `desdeo/api/tests/test_scenario_tensor_constants.py`, and extended the problem
  metadata tests.

#### Changed

- `GET /problem/all` and `GET /problem/all_info` now also return the problems
  reachable through the groups a decision maker owns or belongs to, instead of
  only the problems the user owns. Analysts and admins are unaffected.
- Moved `filter_duplicates`, `collect_saved_solutions` and
  `collect_all_solutions` from `routers/nimbus.py` to `routers/utils.py`. The
  NIMBUS and XNIMBUS routers now import them from there.
- The group decision making websocket endpoint keeps its database session open
  while the group manager is resolved and the connection is registered, and
  closes it afterwards. It was closed before the manager needed it.
- Raised the debug access and refresh token lifetimes in `config.toml` from 15
  and 30 minutes to 480 minutes, for development and testing.
- Solution descriptions expose tensor solver results element by element, as
  `x_1`, `x_2` and `x_1_2` for nested tensors, instead of collapsing a tensor to
  its first element, so a description part can aggregate over one, for example
  the maximum over a schedule (#578).
- The problem's constants are available to solution descriptions, so a part can
  refer to `p_1` rather than having that value written into the expression. The
  solution's own values take precedence over the constants (#578).
- Solution description expressions substitute the known values into the MathJSON
  tree before it is parsed, instead of parsing symbolically and then
  substituting. Rendering a part that aggregates over a few hundred symbols went
  from about 52 s to about 10 ms (#578).
- `/update_metadata` rejects description parts referring to symbols the problem
  does not have. Such a part previously failed only when a description was
  requested (#578).

### Web GUI

#### Added

- Added the CUMULUS method view (`routes/interactive_methods/CUMULUS/`) with its
  page, layout, handlers and types, and an entry in the method selection list.
  It supports classification, saving and removing solutions, intermediate
  solutions, objective constraints, scenario-based initialization and problem
  modification (#550).
- Added a solution description panel to NIMBUS, shown for problems that carry
  solution description metadata.
- Added a cluster band table for SCORE bands
  (`components/custom/score-bands-table/solution-table.svelte`) showing the
  per-objective range and median of each band.
- Added a `footerExtra` snippet to the preferences sidebar, and made
  `numSolutions` optional.
- Added a Playwright authentication setup step and a multi-user GDM SCORE bands
  specification, together with the `dev:gdm-score` script.

#### Changed

- Reworked the GDM SCORE bands page: learning, consensus reaching and decision
  phases, vote synchronization and iteration polling, per-cluster vote counts
  and percentages, per-axis agreement labels, sub-bands and notes, a separate
  layout for the group owner, and an instruction box.
- The SCORE bands visualization now sizes itself from its container and redraws
  through a `ResizeObserver`, instead of a fixed 800 by 600 canvas.
- Regenerated the orval clients for the new and changed endpoints.
- The orval configuration reads the API base URL and the OpenAPI URL from the
  environment, with localhost defaults.
- Replaced the deprecated vitest `workspace` option with `projects`, and split
  the Playwright configuration into `setup`, `gdm-score` and `e2e` projects.

### Documentation

#### Added

- Added a crossover operators explanation notebook
  (`docs/explanation/crossover_operators.ipynb`) covering every crossover
  operator in the framework.
- Added a how-to guide on solving constrained problems with evolutionary
  algorithms (`docs/howtoguides/ea_constraints.ipynb`).
- Added a how-to guide on the XLEMOO method (`docs/howtoguides/xlemoo.ipynb`),
  which executes deterministically.

#### Changed

- Shortened the JOSS paper to at or under 1800 words, as requested by the
  handling editor during pre-review.
- Updated the crossover row of the features table to list every available
  operator, and linked the crossover explanation.
- Added the Zenodo DOI badge to `README.md` and the DOI to `CITATION.cff`, and
  corrected the Read the Docs badge version.
- Added the INDENSYS project (373063) to the funding list in `README.md`.

### Tooling, CI, and deployment

#### Added

- Added `imodels` as a dependency, used by the XLEMOO learning mode for rule
  extraction.
- Added the `cumulus` pytest marker.
- Added ruff per-file ignores for notebooks (`print` statements, module and
  function docstrings, magic values in comparisons).

#### Changed

- Replaced `psycopg2` with `psycopg2-binary` in the `server` group, and
  restricted `griffe` to a mkdocs-compatible version (`<2`).
- Disabled codecov comments on pull requests.
- Bumped the web GUI dependencies: `vite` to 8.0.16, `@sveltejs/kit` to 2.65.2,
  `@sveltejs/vite-plugin-svelte` to 7.1.2, `vitest` and its packages to 4.1.9,
  the Storybook packages to 10.4.6, `@tailwindcss/vite` to 4.3.1, `orval` to
  8.18.0 and `js-yaml` to 4.2.0.

---

## [2.6.0] - 18.6.2026

### Core logic

#### Added

- Added the **ZDT4** and **ZDT6** benchmark test problems, with tests
  (`desdeo/problem/testproblems/zdt_problem.py`) (#512, #515).
- Added the **DTLZ1** and **DTLZ4** benchmark test problems and consolidated the
  DTLZ family into a single `desdeo/problem/testproblems/dtlz_problems.py`
  module, with tests (#517, #518).
- Added the **Lamé superspheres** test problem
  (`desdeo/problem/testproblems/lame_superspheres_problem.py`), with tests (#529).
- Added an optional `seed` argument to the nevergrad solver interface
  (`NevergradGenericOptions` / `NevergradGenericSolver` in
  `desdeo/tools/ng_solver_interfaces.py`) for reproducible gradient-free solves;
  the caller's NumPy RNG state is saved and restored around the solve.

#### Changed

- Renamed the artificial decision maker (ADM) modules to snake_case:
  `ADMAfsar` -> `adm_afsar`, `ADMChen` -> `adm_chen`, and `BaseADM` -> `base_adm`
  (`desdeo/adm/`).
- Renamed `desdeo/tools/GenerateReferencePoints.py` to `generateReferencePoints.py`
  (#520).
- Improvements and fixes to the Gurobi and CVXPY evaluators and the Gurobi
  solver interface (#520).
- Resolved mypy type-checking issues in `desdeo/tools/patterns.py` (#511).

#### Removed

- Removed the standalone `dtlz2_problem.py`; DTLZ2 now lives in the unified
  `dtlz_problems.py` (#517).
- Removed unused ideal-point handling from `desdeo/tools/group_scalarization.py`
  (#537).

#### Fixed

- Corrected LaTeX notation and formulas for several benchmark test problems
  (ZDT4, ZDT6, DTLZ4), and fixed a logic issue in the ZDT6 `g` function so the
  implementation matches its documented definition (#512, #515, #517).
- Fixed an incorrect pytest marker on the ZDT4 problem test.
- Fixed tests that failed due to an incomplete function refactoring.

#### Security

- Removed a reference to a broken/compromised `polyfill` script (the polyfill.io
  supply-chain risk) from the documentation site configuration (`mkdocs.yml`)
  (#516).

### Web API

#### Fixed

- The API test suite is now skipped automatically when the optional `web` extra
  (FastAPI) is not installed, so a core-logic-only installation can run the
  documented `pytest` / `just test` without a collection-time import error.

### Web GUI

#### Removed

- Removed scenario keys from the problem-definition view (#480).

---

## [2.5.0] - 9.6.2026

### Core logic

#### Added

- Added **scenario-based optimization** support: a new `ScenarioModel`/`Scenario`
  model (`desdeo/problem/scenario.py`) that references pooled
  constants/variables/constraints/objectives by index, and tools in
  `desdeo/tools/scenarios.py` for constructing and solving scenario problems
  (`build_scenario_problem`, `build_combined_scenario_problem`,
  `solve_scenario`, `solve_all_scenarios`) (#472).
- Added **stochastic optimization** tools (`desdeo/tools/stochastic.py`):
  `add_expected_asf`, `add_expected_value`, and `add_weighted_scenarios` for
  aggregating objectives over probability-weighted scenarios (#472).
- Added **worst-case robust optimization** (`desdeo/tools/robust.py`):
  `add_worst_case_robust`, using the standard epigraph reformulation over a
  combined scenario problem (#472).
- Added **partial scalarization** (`desdeo/tools/partial_scalarization.py`):
  `add_asf_partial_diff`, a differentiable ASF that scalarizes only the subset
  of objectives present in the reference point (#472).
- Added a **summer cabin electricity** test problem family
  (`summer_cabin_electricity.py`): `summer_cabin_battery_problem`,
  `summer_cabin_battery_problem_split`,
  `summer_cabin_battery_problem_split_scenario`, plus
  `generate_solar_profile` and `generate_summer_cabin_electricity_data`
  helpers (#472).
- Added native **polars vector operations** to the math parser: matrix/array
  random access (extract/exclude with 1-based and end-relative indices),
  matmul, summation, and unary UDFs, with a new
  `tests/test_json_parser_vectors.py` suite (#472).
- Added matrix random access to gurobipy expression parsing (#472).

#### Changed

- Refactored scenario handling: replaced the legacy
  `scenario_keys`/`get_scenario_problem` mechanism in `schema.py` with the new
  `ScenarioModel`, which adds per-scenario probabilities and anticipation info
  for scenario variables (#472).
- Changed evaluator ordering so **scalarization functions are evaluated before
  constraints**, allowing scalarization symbols to be used inside constraints
  (useful when aggregating over multiple scenarios) (#472).
- Updated the math parser and evaluators to support **polars >= 1.41**: native
  polars arithmetic for `+`, `-`, `*`, `/`; `pow` via a unary UDF for constant
  exponents; matmul/extract/exclude/summation/unary via `map_batches`;
  reshape-based tensor unflattening; and a `_safe_hstack` that tolerates an
  empty frame in the simulator evaluator.
- Updated **SCORE Bands** visualization (`desdeo/tools/score_bands.py`):
  scaling now based on `score_json` instead of the raw data, added axis-color
  and cluster-name customization, support for visualizing individual
  solutions, and a new tick value/position calculation.

#### Removed

- Removed the legacy `scenario_keys` handling from the problem schema,
  including `parse_scenario_key_singleton_to_list` and
  `Problem.get_scenario_problem`, superseded by `ScenarioModel` (#472).

#### Fixed

- Fixed type hints and minor issues in `interaction_schema.py`.
- Fixed the Metallurgical application JSON problem file (`MetallAppl.json`).

### Web GUI

#### Added

- Added **automatic breadcrumbs** to the topbar (`topbar-breadcrumbs`
  component), driven by a path-to-label map and shown across the groups,
  interactive-methods, manage-users, methods, and problems layouts.
- Added a **Solution Comparison Table** component
  (`solution-comparison.svelte`) that highlights whether each candidate
  objective value is better than the reference solution.

### Documentation

#### Added

- Added a **scenario-based optimization** explanation guide
  (`docs/explanation/scenarios.md`) and a standalone scenarios notebook,
  inlined/fetched to avoid a heavy notebook in the docs build (#476, #477,
  #478).

#### Changed

- Fixed broken and incorrect links and various typos across the tutorials and
  documentation, and reordered the Explanation navigation (Models/schema,
  Group decision making, Websockets) to match the index order.
- Updated the Discord invite links, which were incorrect.

### Tooling, CI, and deployment

#### Added

- Added an optional **`stochastic`** dependency group (`mpi-sppy`), kept out of
  the default install so the automated tests keep working, at least for now.

#### Changed

- Bumped dependencies: `cvxpy[scip]` to `>= 1.8.0, < 1.9`, pinned `numpy`
  (`>= 2.2.0, < 2.4`) and `cma` for compatibility, and refreshed `uv.lock`.
- Set the notebook `execute` option to `false` in `mkdocs.rtd.yml`, moved the
  scenarios notebook out of the docs build, cleaned notebook outputs, and
  updated `pre-commit`.

---

## [2.4.0] - 14.4.2026

### Core logic

#### Added

- Added **CVXPY solver** support with full integration into the problem/solver
  stack (#466).
- Updated `guess_best_solver` to include CVXPY and to check for a valid Gurobi
  license (#468).

#### Changed

- Updated **gurobipy** implementation: tensor constants can now be used without
  errors (#464).

#### Fixed

- Fixed infinite loop in `dmitry_forest_problem_disc()` (use relative path
  instead of walking up to the `DESDEO` folder), which also caused
  `conftest.py` to hang.

---

### Web API

#### Added

- Added **NAUTILUS Navigator** endpoints `/initialize` and `/navigate`, with
  `NautilusNavigatorInitializationState` and `NautilusNavigatorNavigationState`
  states and unit tests.
- Added **constrained variant** endpoint
  `POST /problem/{problem_id}/constrained_variant` with `VariableFixing`,
  `ConstrainedVariantRequest`, and `ConstrainedVariantResponse` models.
- Added `is_temporary` and `parent_problem_id` fields to `ProblemDB` for
  variant tracking.
- Added **site-selection** endpoints `POST /site-selection/load_metadata` and
  `POST /site-selection/map`, backed by a new `SiteSelectionMetaData` DB model
  (follows the `ForestProblemMetaData` pattern).
- Added **E-NAUTILUS what-if simulation** endpoint
  `POST /method/enautilus/simulate` (ephemeral, no DB writes) with
  `ENautilusSimulateRequest`/`Response`/`StepResult` models and a
  `deprioritize` flag for worst-case selection.
- Added endpoint returning the list of **DM users**.
- Added `/add_new_dm` endpoint (restricted to analyst/admin) and enabled
  analysts/admins to create and manage problems and interactive sessions on
  behalf of DMs.
- Added `fetch_problem_with_role_check` and
  `fetch_interactive_session_with_role_check` helpers in `utils.py` for
  role-aware ownership bypass.
- Added `?target_user_id=` parameter on `POST /session/new` for analysts to
  create sessions on behalf of DMs.
- Added endpoint returning an HTTP exception based on an error code.
- Added tests for the constrained-variant endpoint, the site-selection
  endpoint, and DM-user/problem-ownership behavior.

#### Changed

- Refactored **NAUTILUS Navigator** to follow the E-NAUTILUS patterns: replaced
  legacy manual auth/problem loading with `SessionContextGuard`, moved
  request/response models from `schemas/` to `models/` as `SQLModel`, used
  `Problem.from_problemdb()`, and walked `StateDB.parent` for session-scoped
  parent-chain traversal.
- Deleted `desdeo/api/schemas/` (no longer needed after the model migration).
- Session/problem listing endpoints now return all sessions/problems for
  analysts (own only for DMs); empty lists return `200 + []` instead of `404`.
- Problem action endpoints (delete, solver, JSON, representative sets) now
  allow analyst access to any problem.
- Simplified `DELETE /problem/{problem_id}`: owners can delete any of their
  problems.
- Restricted `POST /add_new_dm` to analyst/admin (was previously public).
- Removed the legacy `/clinic/` router, `ClinicMapRequest`/`Response` models,
  and `clinic_map.py` in favor of the metadata-driven site-selection map.
- Added `401` and `500` login responses to the API/OpenAPI generator.

#### Fixed

- Fixed `SessionContextGuard` HTTP status codes: `404` for missing resources,
  `403` for ownership failures (previously `400` for both).
- Fixed `InteractiveSessionBase` missing `from_attributes=True`, which caused
  `POST /session/new` to return `{}`.
- Fixed swapped arguments in `fetch_interactive_session` (utils.py).
- Fixed `test_delete_problem_unauthorized` and `test_constraint_variant` to
  expect the correct `403`/`404` status codes.

---

### Web GUI

#### Added

- Added rudimentary **Manage Users** page (`/manage-users`) for analysts and
  admins to create DM and analyst accounts; route is server-side guarded and nav
  visibility is role-based (auth store populated on topbar mount).
- Added analyst/admin management of other users' interactive sessions and
  problems: user filter dropdown (default "Myself"), Owner column/field, and
  "Create for" / DM selectors on session and problem creation.
- Added **map metadata upload** dialog on the Problems page (JSON file
  upload); renamed `clinic-map.svelte` to `site-selection-map.svelte` which
  now accepts a `problem_id` prop.
- Added **map interaction** in E-NAUTILUS: click site markers to cycle
  free → restricted → forced; multiple sites per city node are constrained
  together; re-solve with RPM using E-NAUTILUS final objectives as aspiration
  levels; constrained variant inherits the parent problem's solver metadata.
- Added comparison bottom panel with tabbed **Parallel Coordinates /
  Comparison Table** views; solution tab shows the constrained solution with
  the original as a dashed comparison line; "Use this solution" accepts the
  constrained result, "Reset" reverts to the original.
- Added **what-if scenario simulation** in the Decision Journey view: "best"
  (blue) and "worst" (red) buttons per objective, dashed-line overlays with
  hollow-circle markers, and an actual-vs-what-if comparison table with
  colored deltas.
- Added catch-all proxy route `/api/[...path]` that forwards browser API
  calls through `event.fetch` so `handleFetch` intercepts for cookie
  injection and `401`/token-refresh handling.
- Added generated Orval endpoints for NAUTILUS Navigator and enabled Orval
  Zod body-schema generation.
- Added login error display after unsuccessful login attempts.

#### Changed

- Replaced the hardcoded clinic map system with the new metadata-driven
  site-selection map.
- Unrolled tensor variables in RPM results for frontend compatibility
  (e.g. `sv` → `sv_1..sv_60`).
- Updated API client to use correct URLs for debug/deploy; `getUrl` now
  returns a relative `/api/<path>` on the browser side, with a
  `http://localhost:8000` fallback detected via `typeof window === 'undefined'`
  on the server side.
- Removed client-side `401` retry logic from `customFetch` — now handled
  server-side by `handleFetch` via the proxy; removed the dead Vite `/api`
  proxy config from `vite.config.ts`.
- Replaced `$effect` with an explicit `oninput` handler for clearing login
  errors and removed a debug `console.log` from the login server action.
- Default Decision Journey visualization pane height raised to 65% for more
  chart room; selected iteration highlighted with a vertical band.
- Regenerated Orval clients multiple times to pick up new endpoints.

#### Fixed

- Fixed various URL-resolving and access-token cookie issues affecting
  deployment.
- Fixed Orval import mismatches after regeneration
  (`getProblemProblemGetPost`, `addRepresentativeSolutionSet`).

---

### Documentation

#### Added

- Added a guide on how to deploy the fullstack on **OpenShift** using the
  `oc` tool from a terminal.

#### Changed

- Updated deployment documentation and polished deployment files.
- Updated the `webui` README (including the `API_BASE_URL` fix).

---

### Tooling, CI, and deployment

#### Added

- Added a **`justfile`** and the `rust-just` dependency — `just` is a
  drop-in cross-platform replacement for `make` and is available on PyPI.
- Added a Python version of `run_fullstack.sh` so it runs on all
  Python-compatible platforms.
- Added a GitHub workflow for running the Web GUI tests with Vite.
- Added `secrets` to `.gitignore`.

#### Changed

- Updated docs so that references to `make`/`Makefile` now point to
  `just`/`justfile`.
- Updated build and Dockerfiles; switched `npm ci` to `npm install` in
  `webui/Dockerfile`.
- General Rahti deployment testing and configuration updates.

---

## [2.3.0] - 31.3.2026

### Core logic

#### Added

- Added `lagrange_multipliers` field to `SolverResults`; extract duals from
  Ipopt, Bonmin, and Gurobi solvers.
- Added `desdeo/explanations/lagrange.py` with filter, tradeoff, and
  active-objective utilities for Lagrange multiplier analysis.
- Added unit tests for Lagrange utilities and solver integration tests.

#### Fixed

- Fixed a bug where `ScipyMinimizeSolver` and `ScipyDeSolver` returned incorrect
  solutions for problems with `maximize=True` objectives.
- Fixed infinite loop in the Dmitry forest problem (use
  `Path(__file__).resolve()` instead of searching for `"DESDEO"` folder name).

---

### Web API

#### Added

- Added `get-multipliers-info` endpoint to the NIMBUS router.
- Added XNIMBUS (Explainable NIMBUS) `StateKinds`, state fields, and API
  models (`NIMBUSMultiplierRequest`/`Response`).
- Added XNIMBUS router with explainability endpoints; registered in `app.py`.
- Added XNIMBUS API endpoint tests.

#### Changed

- Removed singleton request model classes (`ProblemGetRequest`,
  `GetSessionRequest`, `RepresentativeSolutionSetRequest`) and refactored
  endpoints to use query parameters instead.
- Refactored `SessionContextGuard`: replaced `__call__` with
  `.post`/`.get`/`.delete` methods to eliminate spurious `requestBody` on
  GET/DELETE endpoints in the OpenAPI schema.
- Fixed `SessionContextGuard` swapped-arguments bug (`fetch_interactive_session`
  called with request/session reversed).

#### Fixed

- Fixed cookies being set to `Secure` in dev mode, which broke the UI over HTTP
  connections (e.g., WSL). The `Secure` flag is now derived from the SvelteKit
  `dev` environment setting.

---

### Web GUI

#### Added

- Added XNIMBUS (Explainable NIMBUS) frontend route with explainable layout,
  advanced sidebar, explanation bar charts, and help dialog.
- Added Explainable NIMBUS to the method selection/initialize view.
- Added custom 404 error page.
- Added registration and forgot-password placeholder pages; fixed links
  on the login page.
- Added visual indicators on the login form.
- Added page titles and meta descriptions to all frontend routes.

#### Changed

- Fully migrated to Orval-generated endpoints: replaced all `api.GET`/`api.POST`
  calls with Orval-generated endpoint functions across 19 files (problems, groups,
  NIMBUS, XNIMBUS, SCORE-bands, GDM-SCORE-bands, GNIMBUS, EMO routes).
- Consolidated Orval-generated models and clients into a single file instead of
  splitting across `src/lib/gen/models`.
- Migrated all `components['schemas']` references to direct `$lib/gen/models`
  imports.
- Refactored NIMBUS frontend to Orval handler pattern (removed `+server.ts`
  proxy, `callNimbusAPI`).
- Refactored GNIMBUS `+server.ts` from generic dispatch to individual Orval
  calls.
- Removed unused client files: `client.ts`, `client-types.ts`, `zod-schemas.ts`,
  `zod-types.ts`.
- Removed `openapi-fetch` and `openapi-typescript-fetch` dependencies.
- Renamed "Worsen until" to "Impair until" in NIMBUS constants.

#### Fixed

- Fixed Orval GET-with-body error (pass `undefined` instead of `null` for
  optional body params).
- Fixed stale Orval imports in E-NAUTILUS, problems/handler, and
  problems/define/handler.
- Fixed explanation bar chart / ranking bar chart label overflow (rotate,
  truncate, cap margins).

---

### Documentation

#### Added

- Added guide on how to implement method interfaces in the GUI.

#### Changed

- Updated contributing guide to include instructions for running tests without
  `make`.
- Updated installation documentation for DESDEO on JYU Windows.
- Fixed improperly formatted MkDocs settings for Read the Docs builds.
- Fixed broken cross-references in notebook markdown cells (autorefs to standard
  links).
- Completed sympy evaluator, Pyomo solvers, Nevergrad solver, and Summary of
  Solvers documentation sections.
- Made all documentation code cells executable with real test problems.
- Suppressed sklearn and COBYLA warnings in documentation notebooks.

---

## [2.2.2] - 17.2.2026

### Core logic

_(No core-logic changes in this release.)_

---

### Web API

#### Added

- Added **E-NAUTILUS finalize** state and endpoint.
- Added `ENautilusTreeNodeResponse`, `ENautilusDecisionEventResponse`, and `ENautilusSessionTreeResponse` models.
- Added `GET /method/enautilus/session_tree/{session_id}` endpoint returning all nodes, edges, root IDs, and decision events.
- Added `DELETE /problem/{id}` endpoint for problem deletion.
- Added cascade deletes to `ProblemDB` relationships (solutions, preferences, states, constants, variables, objectives, constraints, etc.).
- Added `ON DELETE CASCADE` to all 15 substate foreign key definitions.
- Added unit test for problem deletion.

#### Changed

- Introduced **`SessionContextGuard`** class, replacing `get_session_context` and `get_session_context_without_request` across all endpoint routers.
- Enabled `PRAGMA foreign_keys=ON` for SQLite connections.
- Added `back_populates` for `StateDB→ProblemDB` relationship.
- Added defensive cleanup in `_attach_substate` for existing orphaned rows.

#### Fixed

- Fixed E-NAUTILUS endpoints to work with the new `SessionContextGuard`.
- Fixed orphaned substate rows causing `UNIQUE` constraint errors after session deletion.
- Added missing docstrings and fixed typos in API models and router utilities.

---

### Web GUI

#### Added

- Added experimental new features for E-NAUTILUS related to tree and decision visualization.
- Added generic **`EndStateView`** component (reuses `FinalResultTable` + CSV download).
- Added **representative solution set selector** to E-NAUTILUS initialization panel; auto-selects when only one set exists, shows warning when none available.
- Added inline session creation with **Combobox dropdown** and "+ New" button for E-NAUTILUS.
- Added **delete and download actions** to problems data table.
- Added input confirmation dialog component.
- Added `syncProblem()` to `methodSelection` store (updates `problem_id` without clearing session/method).

#### Changed

- Replaced E-NAUTILUS final JSON view with `EndStateView`; show only the selected solution.
- Replaced final view toggle buttons with proper **Tabs** component (experimental).
- Replaced dialog-based formulation views with inline expandable rows in Objectives, Constraints, and Extra Functions tabs.
- Replaced plain HTML intermediate points table with **TanStack/sortable table** using colored headers, closeness column, and blue selection border.
- Disabled E-NAUTILUS in method initialize page when problem has no representative solution sets.
- Regenerated API client types for new E-NAUTILUS and delete endpoints.

#### Fixed

- Fixed problem context mismatch when resuming E-NAUTILUS state from a different problem.
- Fixed all `state_referenced_locally` Svelte 5 warnings across 11 components.
- Fixed Svelte 5 `$state` warnings for `bind:this` element references.
- Fixed `finalize_enautilus`: added missing return on error, cleared stale error messages.
- Excluded `mathlive` from Vite `optimizeDeps` to fix KaTeX font 404 errors.
- Disabled Finish button until intermediate point is chosen (E-NAUTILUS).
- Removed duplicate config sync effect in GDM-SCORE-bands config-panel.

## [2.2.1] - 10.2.2026

### Core logic

#### Fixed

- Fixed an issue in `PyomoEvaluator` where **equality-type (EQ) constraints were not added correctly** to the Pyomo model.
- Fixed a small bug in **GDM SCORE band computation** introduced in a previous change.

---

### Web API

#### Added

- Added support for **Representative Solution Sets**:
  - Introduced `RepresentativeSolutionSetRequest`.
  - Added endpoints to create representative solution sets.
  - Added endpoints to retrieve representative solution sets by problem ID and by set ID.
  - Added endpoint to delete a specific representative solution set.
- Added corresponding **unit tests** for representative solution set endpoints.

#### Changed

- Refactored representative solution set endpoints to use `get_session_context`.
- Removed return payload from delete endpoints where it was unnecessary.
- Minor refactoring and cleanup of API router structure.

---

### Documentation

#### Added

- Added **`llms.txt`** and **`llms-full.txt`** documentation files and integrated them into the documentation build.
- Added Read the Docs-specific configuration to ensure **notebooks are executed during RTD builds**.
- Added new Makefile rules for documentation:
  - `docs-fast`: build docs without executing notebooks.
  - `docs-rtd`: build docs with notebook execution (RTD parity).

#### Changed

- Stripped outputs from all notebooks using `nbstripout`.
- Fixed issues with notebooks not executing correctly during documentation builds.
- Polished and reorganized documentation structure (WIP).
- Added missing documentation pages to MkDocs navigation.
- Updated `README.md`:
  - Fixed links to `llms.txt` and `llms-full.txt`.
  - Minor clarifications and cosmetic updates.
- Extended contributing guidelines with additional information on pre-commit hooks.

---

### Tooling, CI, and linting

#### Added

- Added `nbstripout` as a **pre-commit hook**.

#### Changed

- Updated Read the Docs configuration to **install solver binaries** so that optimization notebooks can be executed during documentation builds.
- Refined pre-commit and ruff configuration:
  - Ignored selected boolean-argument warnings.
  - Fixed linter warnings surfaced during documentation audits.
- General cosmetic and formatting fixes across the codebase.

---

### Notes

- This iteration is **documentation- and infrastructure-heavy**, focusing on reproducibility, documentation execution fidelity, and API extensibility.
- Representative Solution Sets introduce new **decision-support abstractions** that are expected to evolve as research workflows mature.
- Several changes are **WIP and research-driven**, and interfaces may still change.

---

## [2.2.0] - 2026-02-03

### Core logic

#### Added

- Added a **seeded population generator** for evolutionary multiobjective optimization:
  - Supports generating populations by perturbing a provided seed solution.
  - Allows controlling the ratio of seeded vs. random solutions.
  - Supports all variable types.

#### Fixed

- Fixed issues in the seeded generator implementation discovered during integration and testing.

---

### Web API

#### Changed

- Refactored session context handling:
  - `get_session_context` is now used consistently in the endpoints.
  - Removed redundant checks around interactive state retrieval; invalid states now raise immediately.
- Applied linter-driven cleanup (removal of deprecated imports, improved import ordering, minor syntax fixes).
- Access tokens are now returned as cookies as well (previously this was a feature just for refresh tokens).

---

### Web GUI

#### Added

- Added a **problem definition page** (WIP), including:
  - Initial problem definition form.
  - Iterative refinements to structure and validation.
- Added initial support for **selecting interactive sessions** in the method-selection view, analogous to problem selection.

#### Changed

- Improved E-NAUTILUS session startup and validation logic.
- Updated session and startup inputs for E-NAUTILUS.
- Fixed missing session information in the E-NAUTILUS `selection` state.
- Refined session settings UI for E-NAUTILUS.
- Improved authentication flow by refreshing access tokens on `401` responses and updating cookies accordingly.

#### Known issues

- Deleting sessions can currently break NIMBUS if it attempts to access states from a deleted session.

---

### Tests

#### Changed

- Improved `Makefile` test rules:
  - Better handling of skipped tests.
  - Added a dedicated `make test-api` rule.
  - General cleanup and variable handling improvements.
- Fixed test setup issues on the home page.

---

### Tooling, CI, and linting

#### Changed

- Applied extensive **ruff-based linting fixes** across the codebase.
- Cleaned up code to satisfy pre-commit hooks.
- Minor workflow and maintenance-related refinements.

---

### Documentation

#### Changed

- Updated `README.md`:
  - Clarified the development status of the Web GUI.
  - Updated installation instructions.
  - Revised funding information.
  - Reordered and expanded project badges, including PyPI version badge.
- Minor documentation fixes and clarifications.

---

### Notes

- Several components (notably the Web GUI and session management) remain **actively evolving research prototypes**.

---

## [2.1.1] - 2026-01-27

### Core logic

#### Changed

- Updated `CBCOptions` parameter name from `sec` to `seconds` to better reflect semantics.
- Removed obsolete pytest tags (`nogithub`) as part of test cleanup.

---

### Web API

_(No functional API changes in this release.)_

---

### Web GUI

#### Added

- Added a **barebones page for adding and inspecting interactive sessions** (WIP).

---

### Tests

#### Changed

- Cleaned up pytest markers:
  - Re-added `githubskip` where appropriate.
  - Removed excessive pytest tags that were unintentionally skipping tests.
  - Added a new `fixme` pytest mark to explicitly label known failing tests with pending issues.
- Updated pytest commands in the `Makefile`.

---

### Workflows / CI

#### Added

- Added a **pre-commit hook GitHub workflow** that runs checks only on changed files in pull requests.
- Integrated **ruff-based linting and formatting** via pre-commit hooks.
- For details about pre-commit hooks (how to install and activate),
  see [the documentation](https://desdeo.readthedocs.io/en/latest/tutorials/contributing/#pre-commit-hooks).

#### Changed

- Updated unit test workflow:
  - Now runs on `master` branch commits and pull requests.
  - Switched dependency management from `pip` to **`uv`**.
  - Added missing pytest tags to ensure correct test selection.

---

### Tooling and linting

#### Changed

- Removed `isort` in favor of **ruff-only** linting and formatting.
- Refined ruff configuration in `pyproject.toml` to be more sensible in practice.
- Fixed minor linting issues revealed by enabling pre-commit hooks.

---

### Documentation

#### Changed

- Updated `README.md`.
- Updated contributing documentation with instructions and expectations for using pre-commit hooks.

---

### Notes

- This release focuses on **developer experience, CI correctness, and test hygiene**.
- No user-facing web-API changes are expected.
- GUI additions are **early-stage and exploratory**.

---

## [2.1.0] - 2026-01-22

### Core logic

#### Added

- Added **Group NIMBUS (GNIMBUS)** method to the core optimization framework.
- Added new ADM variants (ADM2, ADMAfsar) and refactored the ADM codebase with clearer base abstractions.
- Started work on a **resolver–provider–schema–based mechanism** for connecting to external test problem libraries without relying on HTTP (initial support for Pymoo-based problems).
- Added preliminary infrastructure for improved solver metadata handling.

#### Changed

- Reworked the computation of intermediate solutions (WIP) to improve numerical robustness and alignment with theoretical formulations.
- Refactored solver and reference vector handling as part of ongoing structural cleanup.

#### Fixed

- Fixed division-by-zero issues in the GUESS scalarization (implementation previously deviated from the paper).
- Fixed circular imports, mismatched parentheses, and multiple small numerical and structural issues discovered during refactoring.

#### Notes

- Several core-logic changes in this release are **experimental** and may evolve as methodological work continues.

---

### Web API

#### Added

- Added new endpoints and request models for stepping, reverting, and inspecting **E-NAUTILUS** iterations (WIP).
- Added endpoints for retrieving all iterations, votes, confirmations, and intermediate solutions in group decision-making workflows.
- Added support for defining optimization problems via **JSON file uploads**.
- Added new example problems to database initialization scripts.

#### Changed

- Refactored database session handling to propagate active sessions explicitly instead of relying on implicit generators.
- Improved authentication handling: access and refresh tokens are now supported via cookies and explicit `Authorization` headers.
- Continued work on multi-valued constraint handling and intermediate-result computation.

#### Fixed

- Fixed multiple issues in Group NIMBUS–related endpoints, including incorrect group ID usage and broken tests.
- Fixed API inconsistencies in `get_or_initialize`, utopia, and intermediate-solution endpoints.

#### Notes

- Several endpoints and request/response models should be considered **unstable** and subject to change as research workflows mature.

---

### Web GUI

#### Added

- Added initial **GNIMBUS UI** (WIP), including:
  - Group and method selection views.
  - Voting-based decision and compromise phases.
  - End-state views with objective and variable tables and CSV export.
- Added iteration history views with the ability to revert to previous iterations (WIP).
- Added real-time updates via WebSockets for phase changes, iteration updates, and voting results.
- Added new visualizations, including vote bar charts and extended parallel coordinate plot features.

#### Changed

- Migrated OpenAPI client generation to **Orval 8.x** and regenerated client models.
- Refactored preference sidebars, solution tables, and layout components for clarity and experimentation.
- Continued work on authentication and session handling in the GUI (cookies + token-based access).
- Iteratively refined dashboards, top bars, and phase-specific views.

#### Fixed

- Fixed WebSocket reconnection and shutdown handling.
- Fixed phase update propagation, layout resizing issues, tooltip rendering, and visualization inconsistencies.
- Fixed UI behavior during compromise and voting phases (e.g., disabled invalid actions, improved feedback).

#### Notes

- Large parts of the GUI remain **research prototypes**; UI structure, naming, and interaction patterns may change rapidly.

---

## [2.0.0] - 2025-05-16

### Core logic

#### Added

- Initial 2.0 release.

### Web API

#### Added

- Initial 2.0 release.

### Web GUI

#### Added

- Initial 2.0 release.
