"""A cross-impact healthcare 2TBN as a stationary influence diagram.

The network, `datasets/ci_healthcare_2tbn.bif`, is a 2-time-slice Bayesian network fitted to
expert estimates of how a patient's illnesses and care evolve. Its states are labelled by index;
`NODE_NAMES`, `STATE_LABELS` and `STATE_NAMES` give their meanings, and the loaded networks carry
them as variable descriptions, state labels and state descriptions. The decisions are acute care
`LYHt` and whether a geriatric team works at the emergency department, `GER`.

The experts gave no estimates for the assessment unit, `LYH` state 6, where elderly patients mostly
too healthy for hospital are assessed for long-term care. So in every BIF its CPT columns are
invented: death copies the health centre column, and every other CPT averages the health centre
and short-term rehabilitation columns.

The LP path, `ci_healthcare_lp_diagram`, uses the updated `datasets/ci_healthcare_2tbn_pure.bif`
by default, with `GER` decided every step as `GERt` and the own doctor `OMA` decided once per
patient.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

import numpy as np

from desdeo.problem.graphical import (
    DiscreteNetwork,
    DiscreteVariable,
    ObjectiveNode,
    Potential,
    StationaryDiagram,
    StationaryIndexMap,
    StationaryLPIndexMap,
    compile_stationary_diagram,
    compile_stationary_lp,
    full_observation_information_set,
)
from desdeo.problem.schema import Problem

NODE_NAMES = {
    "LYS": "Short-term illness (Lyhytaikainen sairaus)",
    "PIS": "Long-term illness (Pitkäaikainen sairaus)",
    "HHA": "Care-seeking propensity (Hoitoonhakeutumisalttius)",
    "LYH": "Acute care (Lyhytaikainen hoito)",
    "PIH": "Long-term care (Pitkäaikainen hoito)",
    "GER": "Geriatric team at the emergency department (Geriatriapalikka)",
    "OMA": "Own doctor (Omalääkäri)",
    "AST": "Customer satisfaction (Asiakastyytyväisyys)",
    "KUO": "Died (Kuollut)",
}
"""Node name without its slice suffix -> readable name."""

STATE_NAMES = {
    "LYS": [
        "Healthy (Terve)",
        "Mild, likely heals without care (Lievä)",
        "Severe, needs care or risks long-term problems (Vakava)",
        "Life-threatening (Hengenvaarallinen)",
    ],
    "PIS": [
        "Healthy (Terve)",
        "Mild, no active care needed (Lievä)",
        "Severe, needs continuous care (Vakava)",
        "Life-threatening (Hengenvaarallinen)",
    ],
    "HHA": [
        "Overuser, seeks care needlessly (Ramppaaja)",
        "Normal, seeks care mainly when serious (Normaali)",
        "Reluctant, avoids care unless forced (Änkyrä)",
    ],
    "LYH": [
        "None (Ei mitään)",
        "Health centre (Terveyskeskus)",
        "Emergency department (Päivystys)",
        "Hospital (Sairaala)",
        "Home hospital (Kotisairaala)",
        "Short-term rehabilitation (Lyhytaikainen kuntoutus)",
        "Assessment unit (Arviointiyksikkö)",
    ],
    "PIH": [
        "None (Ei mitään)",
        "Family care (Omaishoito)",
        "Home care (Kotihoito)",
        "24-hour assisted living (Ympärivuorokautinen palveluasuminen)",
        "Institutional care (Laitospalvelu)",
    ],
    "GER": ["Yes (Kyllä)", "No (Ei)"],
    "OMA": ["Yes (Kyllä)", "No (Ei)"],
    "AST": ["Good (Hyvä)", "Average (Keskinkertainen)", "Poor (Huono)"],
    "KUO": ["Yes (Kyllä)", "No (Ei)"],
}
"""Node name without its slice suffix -> readable name of each state, in state-index order."""

STATE_LABELS = {
    "LYS": ["Healthy", "Mild", "Severe", "Critical"],
    "PIS": ["Healthy", "Mild", "Severe", "Critical"],
    "HHA": ["Overuser", "Normal", "Reluctant"],
    "LYH": ["None", "Health centre", "Emergency", "Hospital", "Home hospital", "Rehab", "Assessment"],
    "PIH": ["None", "Family care", "Home care", "24h assisted", "Institution"],
    "GER": ["Yes", "No"],
    "OMA": ["Yes", "No"],
    "AST": ["Good", "Average", "Poor"],
    "KUO": ["Yes", "No"],
}
"""Node name without its slice suffix -> short label of each state, in state-index order."""

STEPS_PER_YEAR = 365
"""A time step is one day."""

PIH_COSTS = [0.0, 40.0, 90.0, 180.0, 260.0]
"""Approximate daily cost in euros of each long-term care state, in `STATE_NAMES["PIH"]` order.

Rough Finnish public-sector unit costs at mid-2020s prices, after THL's unit cost reports: the
family carer's allowance and support services, about two home care visits a day, and the daily
cost of a 24-hour assisted living place and of a long-term institutional bed.
"""

LYH_COSTS = [0.0, 130.0, 450.0, 1000.0, 300.0, 350.0, 450.0]
"""Approximate cost in euros of each acute care state, in `STATE_NAMES["LYH"]` order.

A health centre or emergency department state costs one visit; the others cost one day of care:
a somatic specialised care bed-day, a home hospital day, a rehabilitation ward day and a
geriatric assessment unit day.
"""

LYS_ONSET = [0.0025, 0.0002, 0.0001]
"""Daily probability that a healthy patient falls mildly, severely or critically short-term ill, before modifiers."""

LYS_ONSET_BY_PIS = [1.0, 1.5, 2.5, 4.0]
"""Onset multiplier by long-term illness, in `STATE_NAMES["PIS"]` order."""

LYS_ILL = [
    [0.18, 0.81, 0.01, 0.0],
    [0.02, 0.07, 0.90, 0.01],
    [0.0, 0.0, 0.30, 0.70],
]
"""Daily next-state distribution of a mildly, severely and critically ill patient without care.

The mean episode lasts about 5, 10 and 3 days."""

LYS_CARE_EFFECT = [
    [0.0, 1.0, 1.0, 1.0, 1.0, 0.5, 0.5],
    [0.0, 0.3, 0.7, 1.0, 0.8, 0.3, 0.5],
    [0.0, 0.0, 0.8, 1.0, 0.5, 0.0, 0.2],
]
"""How well each acute care state, in `STATE_NAMES["LYH"]` order, treats mild, severe and critical illness, in [0, 1].

Full effect doubles the chance to improve and halves the chance to worsen. Care has no effect
on the onset of illness."""

LYS_RECOVERY_BY_PIS = [1.0, 0.9, 0.75, 0.6]
"""Multiplier of the chance to improve by long-term illness."""

OMA_ONSET = 0.8
"""Onset multiplier with an own doctor."""

GER_WORSENING = 0.8
"""Multiplier of the chance to worsen of a patient treated at the emergency department with a geriatric team there."""

_EMERGENCY = 2
"""`STATE_NAMES["LYH"]` index of the emergency department."""

PIH_ONSET = [1.0, 1.0, 1.0, 0.85, 0.85]
"""Onset multiplier by long-term care, in `STATE_NAMES["PIH"]` order."""

PIS_WORSEN = [0.0003, 0.0002, 0.0002, 0.0]
"""Daily probability that long-term illness worsens by one level, from each level."""

PIS_IMPROVE = [0.0, 0.0001, 0.0002, 0.0005]
"""Daily probability that long-term illness improves by one level, from each level."""

PIS_WORSEN_BY_LYS = [1.0, 1.0, 3.0, 5.0]
"""Multiplier of long-term worsening by short-term illness."""

PIS_WORSEN_BY_PIH = [1.0, 1.0, 0.9, 0.8, 0.8]
"""Multiplier of long-term worsening by long-term care."""

PIS_HOSPITAL_IMPROVE = 3.0
"""Multiplier of long-term improvement during a hospital day, the one acute care with a long-term effect."""

KUO_ANNUAL_BY_PIS = [0.02, 0.05, 0.15, 0.40]
"""Annual baseline probability of death by long-term illness, in `STATE_NAMES["PIS"]` order."""

KUO_ACUTE = [0.0, 0.0001, 0.002, 0.03]
"""Extra daily probability of death by short-term illness, before care, in `STATE_NAMES["LYS"]` order."""

MAX_LIFE_EXPECTANCY = 30.0
"""Default cap in years on life expectancy, which floors mortality at its inverse per year."""

_DATASETS = Path(__file__).parent.parent.parent.parent / "datasets"
_BIF_PATH = _DATASETS / "ci_healthcare_2tbn.bif"
_PURE_BIF_PATH = _DATASETS / "ci_healthcare_2tbn_pure.bif"


def _objective(symbol: str, name: str, parents: list[str], utility: np.ndarray, unit: str) -> ObjectiveNode:
    return ObjectiveNode(
        symbol=symbol,
        name=name,
        parents=parents,
        utility=Potential(variables=parents, shape=list(utility.shape), values=utility.tolist()),
        unit=unit,
    )


def _objectives() -> list[ObjectiveNode]:
    """The four minimised objectives, as described in `ci_healthcare_stationary_diagram`."""
    return [
        _objective(
            "cost",
            "Care cost",
            ["PIHt", "LYHt"],
            np.add.outer(PIH_COSTS, LYH_COSTS),
            "€ per patient-day",
        ),
        _objective(
            "dissatisfaction",
            "Customer dissatisfaction",
            ["ASTt"],
            np.arange(3.0),
            "scale (0-2)",
        ),
        _objective("mortality", "Mortality", ["KUOt"], np.array([STEPS_PER_YEAR, 0.0]), "deaths per patient-year"),
        _objective("illness", "Long-term illness severity", ["PISt"], np.array([0.0, 0.1, 0.4, 0.9]), "severity level"),
    ]


def _load_normalised_network(
    bif_path: Path, cpt_floor: float, max_life_expectancy: float = MAX_LIFE_EXPECTANCY
) -> DiscreteNetwork:
    """The BIF's network with the daily illness and death model, floored CPTs and a background death hazard.

    `LYSt`, `PISt` and `KUOt` are replaced by `_daily_illness`. CPT entries below `cpt_floor` are
    set to 0 and each CPT is rescaled to sum to 1. Then an independent daily death hazard
    `h = 1 / (max_life_expectancy * STEPS_PER_YEAR)` is added to `KUOt`: P(death) becomes
    `h + (1 - h) * P(death)`. So under any policy, mortality is at least `1 / max_life_expectancy`
    deaths per patient-year, a life expectancy of at most `max_life_expectancy` years.
    `math.inf` adds no hazard.
    """
    from desdeo.problem.graphical.adapters.pyagrum import load_network  # noqa: PLC0415

    network = _daily_illness(load_network(bif_path))
    max_cardinality = max(potential.shape[0] for potential in network.potentials.values())
    if not 0 <= cpt_floor < 1 / max_cardinality:
        msg = f"cpt_floor must be in [0, 1/{max_cardinality}), got {cpt_floor}."
        raise ValueError(msg)
    if not max_life_expectancy > 0:
        msg = f"max_life_expectancy must be positive, got {max_life_expectancy}."
        raise ValueError(msg)
    potentials = {}
    for name, potential in network.potentials.items():
        values = np.array(potential.values, dtype=float)
        values[values < cpt_floor] = 0.0
        values /= values.sum(axis=0)
        if name == "KUOt":
            hazard = 1 / (max_life_expectancy * STEPS_PER_YEAR)
            values = (1 - hazard) * values
            values[0] += hazard
        potentials[name] = potential.model_copy(update={"values": values.tolist()})
    return network.model_copy(update={"potentials": potentials})


def _illness_cpt(potential: Potential, cpt: Callable[..., list[float]]) -> Potential:
    """`potential` with its values from `cpt`, called with the parents' state indices by base name."""
    parents = [_base_name(name) for name in potential.variables[1:]]
    values = np.empty(potential.shape)
    for index in np.ndindex(*potential.shape[1:]):
        values[(slice(None), *index)] = cpt(**dict(zip(parents, index, strict=True)))
    return potential.model_copy(update={"values": values.tolist()})


def _short_term_illness(*, GER: int, OMA: int, LYS: int, LYH: int, PIS: int, PIH: int) -> list[float]:  # noqa: N803
    """The daily `LYSt` distribution, from the `LYS_*`, `OMA_ONSET`, `GER_WORSENING` and `PIH_ONSET` rates."""
    if LYS == 0:
        onset = np.array(LYS_ONSET) * LYS_ONSET_BY_PIS[PIS] * PIH_ONSET[PIH] * (OMA_ONSET if OMA == 0 else 1.0)
        return [1 - onset.sum(), *onset]
    row = np.array(LYS_ILL[LYS - 1])
    effect = LYS_CARE_EFFECT[LYS - 1][LYH]
    row[:LYS] *= (1 + effect) * LYS_RECOVERY_BY_PIS[PIS]
    row[LYS + 1 :] *= (1 - effect / 2) * (GER_WORSENING if GER == 0 and LYH == _EMERGENCY else 1.0)
    row[LYS] = 0.0
    row[LYS] = 1 - row.sum()
    return row.tolist()


def _long_term_illness(*, PIS: int, PIH: int, LYS: int, LYH: int) -> list[float]:  # noqa: N803
    """The daily `PISt` distribution, from the `PIS_*` rates."""
    worsen = PIS_WORSEN[PIS] * PIS_WORSEN_BY_LYS[LYS] * PIS_WORSEN_BY_PIH[PIH]
    improve = PIS_IMPROVE[PIS] * (PIS_HOSPITAL_IMPROVE if LYH == 3 else 1.0)  # noqa: PLR2004
    row = np.zeros(len(PIS_WORSEN))
    if len(row) > PIS + 1:
        row[PIS + 1] = worsen
    if PIS > 0:
        row[PIS - 1] = improve
    row[PIS] = 1 - row.sum()
    return row.tolist()


def _death(*, PIS: int, PIH: int, LYS: int, LYH: int) -> list[float]:  # noqa: N803
    """The daily `KUOt` distribution: the `KUO_ANNUAL_BY_PIS` baseline and the `KUO_ACUTE` risk, cut by care."""
    baseline = 1 - (1 - KUO_ANNUAL_BY_PIS[PIS]) ** (1 / STEPS_PER_YEAR)
    acute = KUO_ACUTE[LYS] * (1 - LYS_CARE_EFFECT[LYS - 1][LYH] / 2) if LYS > 0 else 0.0
    death = 1 - (1 - baseline) * (1 - acute)
    return [death, 1 - death]


def _ger_only_at_emergency(potential: Potential, prior: np.ndarray) -> Potential:
    """`potential` with the geriatric team affecting only patients treated at the emergency department.

    In a CPT with `GER` and an acute care parent, a patient with other acute care gets the
    status-quo mix of the values with and without the team, weighted by `GER`'s `prior`.
    `LYHt`'s own CPT is left as it is, since there `GER` changes where patients are sent.
    """
    parents = [_base_name(name) for name in potential.variables[1:]]
    if "GER" not in parents or "LYH" not in parents or _base_name(potential.variables[0]) == "LYH":
        return potential
    values = np.array(potential.values, dtype=float)
    by_team_and_care = np.moveaxis(values, [1 + parents.index("GER"), 1 + parents.index("LYH")], [0, 1])
    elsewhere = np.arange(by_team_and_care.shape[1]) != _EMERGENCY
    mix = np.tensordot(prior, by_team_and_care[:, elsewhere], axes=1)
    by_team_and_care[:, elsewhere] = mix
    return potential.model_copy(update={"values": values.tolist()})


def _daily_illness(network: DiscreteNetwork) -> DiscreteNetwork:
    """`network` with `LYSt`, `PISt` and `KUOt` replaced by the invented daily illness and death model.

    The geriatric team `GER` then affects only patients treated at the emergency department.
    """
    potentials = dict(network.potentials)
    potentials["LYSt"] = _illness_cpt(potentials["LYSt"], _short_term_illness)
    potentials["PISt"] = _illness_cpt(potentials["PISt"], _long_term_illness)
    potentials["KUOt"] = _illness_cpt(potentials["KUOt"], _death)
    prior = np.asarray(potentials["GER"].values, dtype=float)
    potentials = {name: _ger_only_at_emergency(potential, prior) for name, potential in potentials.items()}
    return network.model_copy(update={"potentials": potentials})


def _base_name(name: str) -> str:
    """`name` without its slice suffix `0` or `t`."""
    return name[:-1] if name[-1] in "0t" and name[:-1] in NODE_NAMES else name


def _described(network: DiscreteNetwork) -> DiscreteNetwork:
    """`network` with `NODE_NAMES` as descriptions, `STATE_LABELS` as labels and `STATE_NAMES` as state descriptions."""
    variables = []
    for variable in network.variables:
        base = _base_name(variable.name)
        variables.append(
            DiscreteVariable(
                name=variable.name,
                description=NODE_NAMES[base],
                labels=STATE_LABELS[base],
                state_descriptions=STATE_NAMES[base],
            )
        )
    return network.model_copy(update={"variables": variables})


def ci_healthcare_stationary_diagram(
    *,
    lyh_information_set: list[str] | None = None,
    discount: float = 0.95,
    cpt_floor: float = 1e-8,
    max_life_expectancy: float = MAX_LIFE_EXPECTANCY,
) -> StationaryDiagram:
    """The cross-impact healthcare 2TBN with `LYHt` and `GER` as stationary decisions.

    `GER` observes nothing. A step is one day. All objectives are minimised per-step averages under
    the discounted occupation measure of living patients:

    - `cost`: daily care cost in euros, `PIH_COSTS[PIHt] + LYH_COSTS[LYHt]`;
    - `dissatisfaction`: `ASTt`'s state index, 0 good to 2 poor;
    - `mortality`: the daily death hazard, the probability `KUOt` is "Yes", times `STEPS_PER_YEAR`,
      so deaths per patient-year; at least `1 / max_life_expectancy`;
    - `illness`: `PISt`'s severity weight, 0 healthy to 0.9 life-threatening.

    CPT entries below `cpt_floor` are set to 0 before each CPT is renormalised, because tiny
    entries make solver presolve wrongly prune the compiled MILP. The default floor changes the
    status-quo occupation by at most about 1e-8 and the status-quo objectives by less than 1e-6
    relative.

    Args:
        lyh_information_set: the nodes `LYHt` observes; `None` uses its network parents.
        discount: the discount factor gamma, in (0, 1).
        cpt_floor: entries below it are set to 0, in [0, 1 / largest node cardinality).
        max_life_expectancy: the background death hazard in `KUOt` caps life expectancy at this
            many years; `math.inf` adds no hazard.

    Returns:
        StationaryDiagram: the diagram.
    """
    network = _described(_load_normalised_network(_BIF_PATH, cpt_floor, max_life_expectancy))
    diagram = StationaryDiagram.with_default_information_sets(
        network, {"LYHt": lyh_information_set, "GER": []}, _objectives(), discount=discount
    )
    names = {"LYHt": NODE_NAMES["LYH"], "GER": NODE_NAMES["GER"]}
    decisions = [decision.model_copy(update={"name": names[decision.symbol]}) for decision in diagram.decisions]
    return diagram.model_copy(update={"decisions": decisions})


def ci_healthcare_problem(
    *,
    lyh_information_set: list[str] | None = None,
    discount: float = 0.95,
    cpt_floor: float = 1e-8,
    max_life_expectancy: float = MAX_LIFE_EXPECTANCY,
) -> tuple[Problem, StationaryIndexMap]:
    """`ci_healthcare_stationary_diagram` compiled with `compile_stationary_diagram`.

    Args:
        lyh_information_set: as in `ci_healthcare_stationary_diagram`.
        discount: as in `ci_healthcare_stationary_diagram`.
        cpt_floor: as in `ci_healthcare_stationary_diagram`.
        max_life_expectancy: as in `ci_healthcare_stationary_diagram`.

    Returns:
        tuple[Problem, StationaryIndexMap]: the MILP and its bookkeeping.
    """
    return compile_stationary_diagram(
        ci_healthcare_stationary_diagram(
            lyh_information_set=lyh_information_set,
            discount=discount,
            cpt_floor=cpt_floor,
            max_life_expectancy=max_life_expectancy,
        )
    )


def _renamed(network: DiscreteNetwork, old: str, new: str) -> DiscreteNetwork:
    """`network` with node `old` renamed to `new` in its variables, arcs and CPTs."""

    def rename(name: str) -> str:
        return new if name == old else name

    return DiscreteNetwork(
        name=network.name,
        variables=[variable.model_copy(update={"name": rename(variable.name)}) for variable in network.variables],
        arcs=[(rename(parent), rename(child)) for parent, child in network.arcs],
        potentials={
            rename(name): potential.model_copy(update={"variables": [rename(v) for v in potential.variables]})
            for name, potential in network.potentials.items()
        },
    )


def ci_healthcare_lp_diagram(
    *,
    bif_path: Path = _PURE_BIF_PATH,
    discount: float = 0.95,
    cpt_floor: float = 1e-8,
    renewal: bool = True,
    max_life_expectancy: float = MAX_LIFE_EXPECTANCY,
) -> StationaryDiagram:
    """The cross-impact healthcare 2TBN for `compile_stationary_lp`.

    `GER` is renamed to the slice-t decision `GERt`, made every step. `OMA` is an atemporal
    decision that observes nothing, drawn once per patient. `GERt` and `LYHt` observe their
    full-observation sets. With `renewal`, a patient who dies (`KUOt` "Yes") is replaced by a new
    patient drawn from the slice-0 distribution, so the objectives are per-step averages over a
    constant population. The objectives, the CPT floor and the background death hazard are as in
    `ci_healthcare_stationary_diagram`.

    Args:
        bif_path: the 2TBN, with no arcs from `GER` into slice-0 nodes, since `GERt` is slice-t;
            the default is `datasets/ci_healthcare_2tbn_pure.bif`. The pure and reduced files
            qualify; the original's `GER` -> `AST0` arc is rejected by `classify_2tbn`.
        discount: the discount factor gamma, in (0, 1).
        cpt_floor: entries below it are set to 0, in [0, 1 / largest node cardinality).
        renewal: whether death renews the patient.
        max_life_expectancy: as in `ci_healthcare_stationary_diagram`.

    Returns:
        StationaryDiagram: the diagram.
    """
    network = _renamed(_described(_load_normalised_network(bif_path, cpt_floor, max_life_expectancy)), "GER", "GERt")
    objectives = _objectives()
    renewal_states = {"KUOt": [0]} if renewal else None
    provisional = StationaryDiagram.with_default_information_sets(
        network, {"OMA": [], "GERt": None, "LYHt": None}, objectives, discount=discount, renewal=renewal_states
    )
    information_sets = {
        "OMA": [],
        "GERt": full_observation_information_set(provisional, "GERt"),
        "LYHt": full_observation_information_set(provisional, "LYHt"),
    }
    diagram = StationaryDiagram.with_default_information_sets(
        network, information_sets, objectives, discount=discount, renewal=renewal_states
    )
    names = {"OMA": NODE_NAMES["OMA"], "GERt": NODE_NAMES["GER"], "LYHt": NODE_NAMES["LYH"]}
    decisions = [decision.model_copy(update={"name": names[decision.symbol]}) for decision in diagram.decisions]
    return diagram.model_copy(update={"decisions": decisions})


def ci_healthcare_lp_problem(
    *,
    bif_path: Path = _PURE_BIF_PATH,
    discount: float = 0.95,
    cpt_floor: float = 1e-8,
    renewal: bool = True,
    max_life_expectancy: float = MAX_LIFE_EXPECTANCY,
    atemporal: Literal["randomised", "deterministic"] = "randomised",
) -> tuple[Problem, StationaryLPIndexMap]:
    """`ci_healthcare_lp_diagram` compiled with `compile_stationary_lp`.

    Args:
        bif_path: as in `ci_healthcare_lp_diagram`.
        discount: as in `ci_healthcare_lp_diagram`.
        cpt_floor: as in `ci_healthcare_lp_diagram`.
        renewal: as in `ci_healthcare_lp_diagram`.
        max_life_expectancy: as in `ci_healthcare_lp_diagram`.
        atemporal: as in `compile_stationary_lp`.

    Returns:
        tuple[Problem, StationaryLPIndexMap]: the LP and its bookkeeping.
    """
    return compile_stationary_lp(
        ci_healthcare_lp_diagram(
            bif_path=bif_path,
            discount=discount,
            cpt_floor=cpt_floor,
            renewal=renewal,
            max_life_expectancy=max_life_expectancy,
        ),
        atemporal=atemporal,
    )
