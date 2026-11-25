"""Models related to representing and storing information of problems."""

import json
from pathlib import Path
from types import UnionType
from typing import TYPE_CHECKING, Any

from fastapi import UploadFile
from pydantic import BaseModel, ConfigDict, create_model, field_validator
from sqlalchemy.types import JSON, String, TypeDecorator
from sqlmodel import Column, Field, Relationship, SQLModel

from desdeo.api.models.representative_solution import RepresentativeSolutionSetBase
from desdeo.problem.schema import (
    Constant,
    Constraint,
    DiscreteRepresentation,
    ExtraFunction,
    Objective,
    Problem,
    ScalarizationFunction,
    Simulator,
    SparseTensorConstant,
    Tensor,
    TensorConstant,
    TensorVariable,
    Url,
    Variable,
    VariableDomainTypeEnum,
    VariableType,
    parse_infix_to_func,
)
from desdeo.tools.utils import available_solvers

if TYPE_CHECKING:
    from .archive import UserSavedSolutionDB
    from .generic_states import StateDB
    from .preference import PreferenceDB
    from .scenario import ScenarioModelDB
    from .user import User


class ProblemBase(SQLModel):
    """The base model for `ProblemDB` and related requests/responses."""

    model_config = ConfigDict(from_attributes=True)

    # Model fields
    name: str | None = Field()
    description: str | None = Field()
    is_convex: bool | None = Field(nullable=True, default=None)
    is_linear: bool | None = Field(nullable=True, default=None)
    is_twice_differentiable: bool | None = Field(nullable=True, default=None)
    variable_domain: VariableDomainTypeEnum | None = Field()


class ProblemSelectSolverRequest(SQLModel):
    """Model to request a specific solver for a problem."""

    problem_id: int = Field(description="ID of the problem that the solver is assigned to.")
    solver_string_representation: str = Field(
        description=f"One of the following: {[x for x, _ in available_solvers.items()]}"
    )
    solver_options: dict[str, Any] | None = Field(
        default=None, description="Options stored with the solver and passed to it when solving."
    )


class ProblemAddFromJSONRequest(SQLModel):
    """Model to request addition of a problem based on the contents of a JSON file."""

    json_file: UploadFile


class VariableFixing(BaseModel):
    """Fix a single variable to a specific value via an EQ constraint."""

    variable_symbol: str
    fixed_value: float
    constraint_name: str | None = None


class ConstrainedVariantRequest(BaseModel):
    """Request to create a derived problem with additional EQ constraints fixing variables."""

    variable_fixings: list[VariableFixing]
    name: str | None = None
    is_temporary: bool = True


class ConstrainedVariantResponse(BaseModel):
    """Response after creating a constrained variant."""

    problem_id: int
    parent_problem_id: int
    name: str
    is_temporary: bool
    n_constraints_added: int


class ProblemInfo(ProblemBase):
    """Problem info request return data."""

    id: int
    user_id: int

    name: str
    description: str
    is_convex: bool | None
    is_linear: bool | None
    is_twice_differentiable: bool | None
    variable_domain: VariableDomainTypeEnum

    constants: list["ConstantDB"] | None
    tensor_constants: list["TensorConstantDB"] | None
    # sparse tensor constants can be very large, so they are not sent with every problem fetch
    variables: list["VariableDB"] | None
    tensor_variables: list["TensorVariableDB"] | None
    objectives: list["ObjectiveDB"]
    constraints: list["ConstraintDB"] | None
    scalarization_funcs: list["ScalarizationFunctionDB"] | None
    extra_funcs: list["ExtraFunctionDB"] | None
    discrete_representation: "DiscreteRepresentationDB | None"
    simulators: list["SimulatorDB"] | None

    problem_metadata: "ProblemMetaDataPublic | None"


class ProblemInfoSmall(ProblemBase):
    """Problem info request return data, but smaller."""

    id: int
    user_id: int

    name: str
    description: str
    is_convex: bool | None
    is_linear: bool | None
    is_twice_differentiable: bool | None
    variable_domain: VariableDomainTypeEnum

    problem_metadata: "ProblemMetaDataPublic | None"


class ProblemDB(ProblemBase, table=True):
    """The table model to represent the `Problem` class in the database."""

    model_config = ConfigDict(from_attributes=True)

    # Database specific
    id: int | None = Field(primary_key=True, default=None)
    user_id: int | None = Field(foreign_key="user.id", default=None)

    # Model fields
    name: str = Field()
    description: str = Field()
    is_convex: bool | None = Field(nullable=True, default=None)
    is_linear: bool | None = Field(nullable=True, default=None)
    is_twice_differentiable: bool | None = Field(nullable=True, default=None)
    variable_domain: VariableDomainTypeEnum = Field()

    # Variant tracking
    is_temporary: bool = Field(default=False)
    parent_problem_id: int | None = Field(default=None, foreign_key="problemdb.id")

    # Back populates
    user: "User" = Relationship(back_populates="problems")
    solutions: list["UserSavedSolutionDB"] = Relationship(back_populates="problem", cascade_delete=True)
    preferences: list["PreferenceDB"] = Relationship(back_populates="problem", cascade_delete=True)
    states: list["StateDB"] = Relationship(back_populates="problem", cascade_delete=True)

    # Populated by other models
    constants: list["ConstantDB"] = Relationship(back_populates="problem", cascade_delete=True)
    tensor_constants: list["TensorConstantDB"] = Relationship(back_populates="problem", cascade_delete=True)
    sparse_tensor_constants: list["SparseTensorConstantDB"] = Relationship(
        back_populates="problem", cascade_delete=True
    )
    variables: list["VariableDB"] = Relationship(back_populates="problem", cascade_delete=True)
    tensor_variables: list["TensorVariableDB"] = Relationship(back_populates="problem", cascade_delete=True)
    objectives: list["ObjectiveDB"] = Relationship(back_populates="problem", cascade_delete=True)
    constraints: list["ConstraintDB"] = Relationship(back_populates="problem", cascade_delete=True)
    scalarization_funcs: list["ScalarizationFunctionDB"] = Relationship(back_populates="problem", cascade_delete=True)
    extra_funcs: list["ExtraFunctionDB"] = Relationship(back_populates="problem", cascade_delete=True)
    discrete_representation: "DiscreteRepresentationDB" = Relationship(back_populates="problem", cascade_delete=True)
    simulators: list["SimulatorDB"] = Relationship(back_populates="problem", cascade_delete=True)
    problem_metadata: "ProblemMetaDataDB" = Relationship(back_populates="problem", cascade_delete=True)
    scenario_models: list["ScenarioModelDB"] = Relationship(back_populates="base_problem")

    @classmethod
    def from_problem(cls, problem_instance: Problem, user: "User") -> "ProblemDB":
        """Initialized the model from an instance of `Problem`.

        Args:
            problem_instance (Problem): the `Problem` instance from which to initialize
                a `ProblemDB` model.
            user (User): the user the instance of `ProblemDB` is assigned to.

        Returns:
            ProblemDB: the new instance of `ProblemDB`.
        """
        scalar_constants = (
            [const for const in problem_instance.constants if isinstance(const, Constant)]
            if problem_instance.constants is not None
            else []
        )
        tensor_constants = (
            [const for const in problem_instance.constants if isinstance(const, TensorConstant)]
            if problem_instance.constants is not None
            else []
        )
        sparse_tensor_constants = (
            [const for const in problem_instance.constants if isinstance(const, SparseTensorConstant)]
            if problem_instance.constants is not None
            else []
        )
        scalar_variables = [var for var in problem_instance.variables if isinstance(var, Variable)]
        tensor_variables = [var for var in problem_instance.variables if isinstance(var, TensorVariable)]
        return cls(
            user_id=user.id,
            name=problem_instance.name,
            description=problem_instance.description,
            is_convex=problem_instance.is_convex_,
            is_linear=problem_instance.is_linear_,
            is_twice_differentiable=problem_instance.is_twice_differentiable_,
            variable_domain=problem_instance.variable_domain,
            constants=[ConstantDB.model_validate(const) for const in scalar_constants],
            tensor_constants=[TensorConstantDB.model_validate(const) for const in tensor_constants],
            sparse_tensor_constants=[SparseTensorConstantDB.model_validate(const) for const in sparse_tensor_constants],
            variables=[VariableDB.model_validate(var) for var in scalar_variables],
            tensor_variables=[TensorVariableDB.model_validate(var) for var in tensor_variables],
            objectives=[ObjectiveDB.model_validate(obj) for obj in problem_instance.objectives],
            constraints=(
                [ConstraintDB.model_validate(con) for con in problem_instance.constraints]
                if problem_instance.constraints is not None
                else []
            ),
            scalarization_funcs=(
                [ScalarizationFunctionDB.model_validate(scal) for scal in problem_instance.scalarization_funcs]
                if problem_instance.scalarization_funcs is not None
                else []
            ),
            extra_funcs=(
                [ExtraFunctionDB.model_validate(extra) for extra in problem_instance.extra_funcs]
                if problem_instance.extra_funcs is not None
                else []
            ),
            discrete_representation=(
                DiscreteRepresentationDB.model_validate(problem_instance.discrete_representation)
                if problem_instance.discrete_representation is not None
                else None
            ),
            simulators=(
                [SimulatorDB.model_validate(sim) for sim in problem_instance.simulators]
                if problem_instance.simulators is not None
                else []
            ),
        )


### PROBLEM METADATA ###
class ForestProblemMetaData(SQLModel, table=True):
    """A problem metadata class to hold UTOPIA forest problem specific information."""

    id: int | None = Field(primary_key=True, default=None)
    metadata_id: int | None = Field(foreign_key="problemmetadatadb.id", default=None)

    metadata_type: str = "forest_problem_metadata"

    map_json: str = Field()
    schedule_dict: dict = Field(sa_column=Column(JSON))
    years: list[str] = Field(sa_column=Column(JSON))
    stand_id_field: str = Field()
    stand_descriptor: dict | None = Field(sa_column=Column(JSON), default=None)
    compensation: float | None = Field(default=None)

    metadata_instance: "ProblemMetaDataDB" = Relationship(back_populates="forest_metadata")


class RepresentativeNonDominatedSolutions(RepresentativeSolutionSetBase, SQLModel, table=True):
    """A problem metadata class to store representative solutions sets, i.e., non-dominated sets...

    A problem metadata class to store representative solutions sets, i.e., non-dominated sets that
    represent/approximate the Pareto optimal solution set of the problem.

    Note:
        It is assumed that the solution set is non-dominated.
    """

    id: int | None = Field(primary_key=True, default=None)
    metadata_id: int | None = Field(foreign_key="problemmetadatadb.id", default=None)
    metadata_type: str = "representative_non_dominated_solutions"

    solution_data: dict[str, list[float]] = Field(
        sa_column=Column(JSON),
        description="The non-dominated solutions. It is assumed that columns "
        "exist for each variable and objective function. For functions, the "
        "`_min` variant should be present, and any tensor variables should be "
        "unrolled.",
    )
    ideal: dict[str, float] = Field(
        sa_column=Column(JSON), description="The ideal objective function values of the representative set."
    )
    nadir: dict[str, float] = Field(
        sa_column=Column(JSON), description="The nadir objective function values of the representative set."
    )

    metadata_instance: "ProblemMetaDataDB" = Relationship(back_populates="representative_nd_metadata")


class SolverSelectionMetadata(SQLModel, table=True):
    """A problem metadata class to store the preferred solver of a problem.

    A problem metadata class to store the preferred solver of a problem.
    See desdeo/tools/utils.py -> available_solvers for available solvers.
    """

    id: int | None = Field(primary_key=True, default=None)
    metadata_id: int | None = Field(foreign_key="problemmetadatadb.id", default=None)

    metadata_type: str = "solver_selection_metadata"

    # The solver's string representation is used in endpoints to fetch the proper solver from available solvers.
    solver_string_representation: str = Field(description="The string representation of the selected solver.")
    solver_options: dict[str, Any] | None = Field(
        sa_column=Column(JSON),
        default=None,
        description="Options passed to the solver; requests' solver options override them per key.",
    )

    metadata_instance: "ProblemMetaDataDB" = Relationship(back_populates="solver_selection_metadata")


class SiteSelectionMetaData(SQLModel, table=True):
    """A problem metadata class to hold site selection problem specific information.

    Stores geographic data and variable mappings needed to visualize binary
    site-selection solutions on a map (e.g., clinic placement, facility location).
    """

    id: int | None = Field(primary_key=True, default=None)
    metadata_id: int | None = Field(foreign_key="problemmetadatadb.id", default=None)

    metadata_type: str = "site_selection_metadata"

    # Geographic data (embedded JSON, not file paths)
    sites_json: str = Field(description="JSON array: [{name, node, lat, lon}, ...] one per site variable")
    nodes_json: str = Field(description="JSON array: [{name, lat, lon, size}, ...] one per map node")
    travel_time_matrix_json: str = Field(description="JSON: 2D list[list[float]], shape [n_nodes, n_nodes]")

    # Variable mapping
    site_variable_symbols: list[str] = Field(
        sa_column=Column(JSON), description="Ordered list of site variable symbols matching sites_json positions"
    )
    coverage_variable_symbols: list[str] | None = Field(
        sa_column=Column(JSON),
        default=None,
        description="Ordered list of coverage variable symbols matching nodes_json positions, or None",
    )

    # Display config
    coverage_threshold: float = Field(default=15.0, description="Threshold for coverage edges (e.g., minutes, km)")

    metadata_instance: "ProblemMetaDataDB" = Relationship(back_populates="site_selection_metadata")


class GraphicalModelMetaData(SQLModel, table=True):
    """Metadata for a graphical model (Bayesian network / influence diagram) compiled `Problem`.

    Mirrors `SiteSelectionMetaData`'s JSON-blob-column pattern rather than `ScenarioModelDB`'s
    relational one: see `.claude/desdeo-graphical-models-plan.md`'s Phase 3 checklist item and
    design decisions table ("Compiled-model metadata ... persists via the API's
    `ProblemMetaDataDB` side-table pattern, not a field on core `Problem`"). Nothing in the
    current API queries *into* a stored problem's substructure at the SQL level (unlike
    `ScenarioModelDB`, whose relational mapping exists specifically for its polymorphic pools
    and per-leaf scenario dispatch) -- a JSON blob per document is sufficient here, same as
    `SiteSelectionMetaData`'s `sites_json`/`nodes_json`/`travel_time_matrix_json`.

    Each JSON column round-trips one `problem/graphical` pydantic model via `.model_dump_json()`/
    `.model_validate_json()`: `network_json` <-> `DiscreteNetwork`, `annotation_json` <->
    `DecisionAnnotation`, `rjt_json` <-> `RootedJunctionTree` (Phase 3). `index_map_json` is
    Phase 4's `IndexMap`, returned alongside the compiled `Problem` by `compile_diagram` -- it
    stays `None` until a Phase 4/7 compile step populates it, since nothing before that point has
    an `IndexMap` to store.
    """

    id: int | None = Field(primary_key=True, default=None)
    metadata_id: int | None = Field(foreign_key="problemmetadatadb.id", default=None)

    metadata_type: str = "graphical_model_metadata"

    network_json: str = Field(description="JSON-serialised `desdeo.problem.graphical.DiscreteNetwork`")
    annotation_json: str = Field(description="JSON-serialised `desdeo.problem.graphical.DecisionAnnotation`")
    rjt_json: str | None = Field(
        default=None, description="JSON-serialised `desdeo.problem.graphical.RootedJunctionTree`, once built"
    )
    index_map_json: str | None = Field(
        default=None, description="JSON-serialised `IndexMap` (Phase 4), once the diagram has been compiled"
    )
    assumptions_json: str | None = Field(
        default=None,
        description=(
            "JSON-serialised `desdeo.problem.graphical.DiagramAssumptions` of a hypothetical problem; "
            "`network_json` is then already conditioned on them"
        ),
    )

    metadata_instance: "ProblemMetaDataDB" = Relationship(back_populates="graphical_model_metadata")


class StationaryModelMetaData(SQLModel, table=True):
    """Metadata for a `Problem` compiled from a stationary 2TBN diagram with `compile_stationary_lp`."""

    id: int | None = Field(primary_key=True, default=None)
    metadata_id: int | None = Field(foreign_key="problemmetadatadb.id", default=None)

    metadata_type: str = "stationary_model_metadata"

    diagram_json: str = Field(description="JSON-serialised `desdeo.problem.graphical.StationaryDiagram`")
    index_map_json: str = Field(description="JSON-serialised `desdeo.problem.graphical.StationaryLPIndexMap`")

    metadata_instance: "ProblemMetaDataDB" = Relationship(back_populates="stationary_model_metadata")


class StartingSolutionMetaData(SQLModel, table=True):
    """A stored starting solution, which CUMULUS starts from when its initialization gives no starting point.

    Not copied to modified copies of the problem, where it may be infeasible.
    """

    id: int | None = Field(primary_key=True, default=None)
    metadata_id: int | None = Field(foreign_key="problemmetadatadb.id", default=None)

    metadata_type: str = "starting_solution_metadata"

    name: str = Field(description="A short name of the solution, e.g. 'Status quo'.")
    solver_results: dict[str, Any] = Field(
        sa_column=Column(JSON), description="The solution as a `SolverResults.model_dump()`."
    )

    metadata_instance: "ProblemMetaDataDB" = Relationship(back_populates="starting_solution_metadata")


class StationaryModelMetaDataPublic(SQLModel):
    """Response model for `StationaryModelMetaData`, without the diagram and index map."""

    id: int | None
    metadata_type: str


class DescriptionPart(BaseModel):
    """A single part of a solution description template.

    A part is either a static text string or a computed value derived from solver results.
    Exactly one of `text`, `symbol`, or `expression` should be set.

    - `text`: included verbatim in the output.
    - `symbol`: looks up a key from `optimal_variables` or `optimal_objectives`.
    - `expression`: a MathJSON expression evaluated against the solver result values.

    When `symbol` or `expression` is used, `label` is prepended and `suffix` is appended.
    `format_spec` is a Python format spec string (e.g. `".0f"`, `".2f"`) applied to the value.
    """

    text: str | None = None
    label: str | None = None
    symbol: str | None = None
    expression: list | None = None
    format_spec: str | None = None
    suffix: str | None = None


class SolutionDescriptionMetaData(SQLModel, table=True):
    """Metadata for generating a human-readable description of a solution."""

    id: int | None = Field(primary_key=True, default=None)
    metadata_id: int | None = Field(foreign_key="problemmetadatadb.id", default=None)

    metadata_type: str = "solution_description_metadata"

    parts: list[DescriptionPart] = Field(sa_column=Column(JSON))
    separator: str = Field(default="\n")

    metadata_instance: "ProblemMetaDataDB" = Relationship(back_populates="solution_description_metadata")


class ProblemMetaDataDB(SQLModel, table=True):
    """Store Problem MetaData to DB with this class."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)

    forest_metadata: list[ForestProblemMetaData] = Relationship(back_populates="metadata_instance", cascade_delete=True)
    representative_nd_metadata: list[RepresentativeNonDominatedSolutions] = Relationship(
        back_populates="metadata_instance", cascade_delete=True
    )
    solver_selection_metadata: list[SolverSelectionMetadata] = Relationship(
        back_populates="metadata_instance", cascade_delete=True
    )
    site_selection_metadata: list[SiteSelectionMetaData] = Relationship(
        back_populates="metadata_instance", cascade_delete=True
    )
    solution_description_metadata: list[SolutionDescriptionMetaData] = Relationship(
        back_populates="metadata_instance", cascade_delete=True
    )
    graphical_model_metadata: list[GraphicalModelMetaData] = Relationship(
        back_populates="metadata_instance", cascade_delete=True
    )
    stationary_model_metadata: list[StationaryModelMetaData] = Relationship(
        back_populates="metadata_instance", cascade_delete=True
    )
    starting_solution_metadata: list[StartingSolutionMetaData] = Relationship(
        back_populates="metadata_instance", cascade_delete=True
    )
    problem: ProblemDB = Relationship(back_populates="problem_metadata")

    @property
    def all_metadata(
        self,
    ) -> list[
        ForestProblemMetaData
        | RepresentativeNonDominatedSolutions
        | SolverSelectionMetadata
        | SiteSelectionMetaData
        | SolutionDescriptionMetaData
        | GraphicalModelMetaData
        | StationaryModelMetaData
        | StartingSolutionMetaData
    ]:
        """Return all metadata in one list."""
        return (
            (self.forest_metadata or [])
            + (self.representative_nd_metadata or [])
            + (self.solver_selection_metadata or [])
            + (self.site_selection_metadata or [])
            + (self.solution_description_metadata or [])
            + (self.graphical_model_metadata or [])
            + (self.stationary_model_metadata or [])
            + (self.starting_solution_metadata or [])
        )


class ProblemMetaDataPublic(SQLModel):
    """Response model for ProblemMetaData."""

    problem_id: int

    forest_metadata: list[ForestProblemMetaData] | None
    representative_nd_metadata: list[RepresentativeNonDominatedSolutions] | None
    site_selection_metadata: list[SiteSelectionMetaData] | None
    solution_description_metadata: list[SolutionDescriptionMetaData] | None
    graphical_model_metadata: list[GraphicalModelMetaData] | None
    stationary_model_metadata: list[StationaryModelMetaDataPublic] | None


class ProblemMetaDataGetRequest(SQLModel):
    """Request model for getting specific type of metadata from a specific problem."""

    problem_id: int
    metadata_type: str


### PATH TYPES ###
class PathOrUrlType(TypeDecorator):
    """Helper class for dealing with Paths and Urls."""

    impl = JSON
    cache_ok = True

    def process_bind_param(self, value: Path | Url | None, dialect):
        """Convert to string or JSON."""
        if value is None:
            return None
        elif isinstance(value, Path):  # noqa: RET505
            return {"_type": "path", "value": str(value)}
        elif isinstance(value, Url):
            return {"_type": "url", "value": value.model_dump()}
        else:
            raise ValueError(f"Unsupported type: {type(value)}")

    def process_result_value(self, value, dialect):
        """Convert back to Path or URL."""
        if value is None:
            return None
        elif isinstance(value, dict) and "_type" in value:  # noqa: RET505
            if value["_type"] == "path":
                return Path(value["value"])
            elif value["_type"] == "url":  # noqa: RET505
                return Url(**value["value"])
        raise ValueError(f"Invalid format: {value}")


class PathOrUrlListType(TypeDecorator):
    """SQLAlchemy custom type to convert list[Path | Url] to JSON."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: list[Path | Url] | None, dialect):
        """Serialize list[Path | Url] to JSON."""
        if value is None:
            return None

        serialized = []
        for item in value:
            if isinstance(item, Path):
                serialized.append({"_type": "path", "value": str(item)})
            elif isinstance(item, Url):
                serialized.append({"_type": "url", "value": item.model_dump()})
            else:
                raise TypeError(f"Unsupported item type in list: {type(item)}")

        return json.dumps(serialized)

    def process_result_value(self, value, dialect):
        """Deserialize JSON to list[Path | Url]."""
        if value is None:
            return None

        try:
            items = json.loads(value)
            result = []
            for item in items:
                if item["_type"] == "path":
                    result.append(Path(item["value"]))
                elif item["_type"] == "url":
                    result.append(Url(**item["value"]))
                else:
                    raise ValueError(f"Unknown _type: {item.get('_type')}")
            return result  # noqa: TRY300
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            raise ValueError(f"Invalid format for PathListType: {value}") from e


def from_pydantic(
    model_class: BaseModel,
    name: str,
    union_type_conversions: dict[type, type] | None = None,
    base_model: SQLModel = SQLModel,
) -> SQLModel:
    """Creates an SQLModel class from a pydantic model.

    Args:
        model_class (BaseClass): the pydantic class to be converted.
        name (str): the name given to the class.
        union_type_conversions (dict[type, type], optional): union type conversion table. This is needed, because
            SQLAlchemy expects all table columns to have a specific value. For example, a field with a type like
            `int | float | bool` cannot be stored in a database table because the field's type
            is ambiguous. In this case, storing whichever value originally stored in a the field as a
            `float` will suffice (because `int` and `bool` can be represented by floats).
            Therefore, a type conversion, such as `{int | float | bool: float}` is expected.
            Defaults to `None`.
        base_model (SQLModel, optional): a base SQLModel to override problematic fields in the `model_class`, such
            as lists or derived nested types. The base class may have custom validators to help convert
            these values into something more suitable to be stored in a database. Often storing the JSON
            representation of the problematic types is enough. If the `model_class` consists of only
            fields with primitive types, this argument can be left to its default value. Defaults to SQLModel.

    Raises:
        TypeError: one or more type conversions are missing for union types.

    Returns:
        SQLModel: the SQLModel corresponding to `model_class`.
    """
    # collect field in the base model, if defined, do not try to convert the type
    base_fields = base_model.model_fields

    if union_type_conversions is None:
        union_type_conversions = {}

    field_definitions = {}
    for field_name, field_info in model_class.model_fields.items():
        if field_name in base_fields:
            annotation = base_fields[field_name].annotation
            field_definitions[field_name] = (annotation, base_fields[field_name])
            continue

        if type(field_type := field_info.annotation) is UnionType:
            if field_type not in union_type_conversions:
                raise TypeError("Missing Union type conversion")

            annotation = union_type_conversions[field_type]
        else:
            annotation = field_info.annotation

        field_definitions[field_name] = (annotation, field_info)

    return create_model(name, __base__=base_model, **field_definitions)


class _TensorConstant(SQLModel):
    """Helper class to override the field types of nested and list types."""

    values: Tensor = Field(sa_column=Column(JSON))
    shape: list[int] = Field(sa_column=Column(JSON))


_BaseTensorConstantDB = from_pydantic(
    TensorConstant,
    "_BaseTensorConstantDB",
    union_type_conversions={VariableType | None: float | None},
    base_model=_TensorConstant,
)


class TensorConstantDB(_BaseTensorConstantDB, table=True):
    """The SQLModel equivalent to `TensorConstant`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(default=None, foreign_key="problemdb.id")
    scenario_model_id: int | None = Field(default=None, foreign_key="scenariomodeldb.id")

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="tensor_constants")
    scenario_model: "ScenarioModelDB" = Relationship(back_populates="tensor_constants")


class _SparseTensorConstant(SQLModel):
    """Helper class to override the field types of list types."""

    shape: list[int] = Field(sa_column=Column(JSON))
    indices: list[list[int]] = Field(sa_column=Column(JSON))
    values: list[float] = Field(sa_column=Column(JSON))


_BaseSparseTensorConstantDB = from_pydantic(
    SparseTensorConstant,
    "_BaseSparseTensorConstantDB",
    base_model=_SparseTensorConstant,
)


class SparseTensorConstantDB(_BaseSparseTensorConstantDB, table=True):
    """The SQLModel equivalent to `SparseTensorConstant`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(default=None, foreign_key="problemdb.id")

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="sparse_tensor_constants")


_ConstantDB = from_pydantic(Constant, "_ConstantDB", union_type_conversions={VariableType: float})


class ConstantDB(_ConstantDB, table=True):
    """The SQLModel equivalent to `Constant`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)
    scenario_model_id: int | None = Field(foreign_key="scenariomodeldb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="constants")
    scenario_model: "ScenarioModelDB" = Relationship(back_populates="constants")


_VariableDB = from_pydantic(
    Variable,
    "_VariableDB",
    union_type_conversions={VariableType: float, VariableType | None: float | None},
)


class VariableDB(_VariableDB, table=True):
    """The SQLModel equivalent to `Variable`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)
    scenario_model_id: int | None = Field(foreign_key="scenariomodeldb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="variables")
    scenario_model: "ScenarioModelDB" = Relationship(back_populates="variables")


class _TensorVariable(SQLModel):
    """Helper class to override the field types of nested and list types."""

    initial_values: Tensor | None = Field(sa_column=Column(JSON))
    lowerbounds: Tensor | None = Field(sa_column=Column(JSON))
    upperbounds: Tensor | None = Field(sa_column=Column(JSON))
    shape: list[int] = Field(sa_column=Column(JSON))


_TensorVariableDB = from_pydantic(
    TensorVariable,
    "_TensorVariableDB",
    union_type_conversions={VariableType: float, VariableType | None: float | None},
    base_model=_TensorVariable,
)


class TensorVariableDB(_TensorVariableDB, table=True):
    """The SQLModel equivalent to `TensorVariable`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)
    scenario_model_id: int | None = Field(foreign_key="scenariomodeldb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="tensor_variables")
    scenario_model: "ScenarioModelDB" = Relationship(back_populates="tensor_variables")


class _Objective(SQLModel):
    """Helper class to override the fields of nested and list types, and Paths."""

    func: list | None = Field(sa_column=Column(JSON, nullable=True))
    surrogates: list[Path] | None = Field(sa_column=Column(PathOrUrlListType), default=None)
    simulator_path: Path | Url | None = Field(sa_column=Column(PathOrUrlType), default=None)


_ObjectiveDB = from_pydantic(
    Objective,
    "_ObjectiveDB",
    union_type_conversions={
        str | None: str | None,
        float | None: float | None,
        Path | Url | None: PathOrUrlType | None,
    },
    base_model=_Objective,
)


class ObjectiveDB(_ObjectiveDB, table=True):
    """The SQLModel equivalent to `Objective`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)
    scenario_model_id: int | None = Field(foreign_key="scenariomodeldb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="objectives")
    scenario_model: "ScenarioModelDB" = Relationship(back_populates="objectives")


class _Constraint(SQLModel):
    """Helper class to override the fields of nested and list types, and Paths."""

    func: list = Field(sa_column=Column(JSON))
    surrogates: list[Path] | None = Field(sa_column=Column(PathOrUrlListType), default=None)
    simulator_path: Path | Url | None = Field(sa_column=Column(PathOrUrlType), default=None)

    _parse_infix_to_func = field_validator("func", mode="before")(parse_infix_to_func)


_ConstraintDB = from_pydantic(
    Constraint,
    "_ConstraintDB",
    union_type_conversions={
        str | None: str | None,
        float | None: float | None,
        Path | Url | None: PathOrUrlType | None,
    },
    base_model=_Constraint,
)


class ConstraintDB(_ConstraintDB, table=True):
    """The SQLModel equivalent to `Constraint`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)
    scenario_model_id: int | None = Field(foreign_key="scenariomodeldb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="constraints")
    scenario_model: "ScenarioModelDB" = Relationship(back_populates="constraints")


class _ScalarizationFunction(SQLModel):
    """Helper class to override the fields of nested and list types, and Paths."""

    func: list = Field(sa_column=Column(JSON))


_ScalarizationFunctionDB = from_pydantic(
    ScalarizationFunction,
    "_ScalarizationFunctionDB",
    union_type_conversions={str | None: str | None},
    base_model=_ScalarizationFunction,
)


class ScalarizationFunctionDB(_ScalarizationFunctionDB, table=True):
    """The SQLModel equivalent to `ScalarizationFunction`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)
    scenario_model_id: int | None = Field(foreign_key="scenariomodeldb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="scalarization_funcs")
    scenario_model: "ScenarioModelDB" = Relationship(back_populates="scalarization_funcs")


class _ExtraFunction(SQLModel):
    """Helper class to override the fields of nested and list types, and Paths."""

    func: list = Field(sa_column=Column(JSON))
    surrogates: list[Path] | None = Field(sa_column=Column(PathOrUrlListType), default=None)
    simulator_path: Path | Url | None = Field(sa_column=Column(PathOrUrlType), default=None)


_ExtraFunctionDB = from_pydantic(
    ExtraFunction,
    "_ExtraFunctionDB",
    union_type_conversions={
        str | None: str | None,
        Path | Url | None: PathOrUrlType | None,
    },
    base_model=_ExtraFunction,
)


class ExtraFunctionDB(_ExtraFunctionDB, table=True):
    """The SQLModel equivalent to `ExtraFunction`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)
    scenario_model_id: int | None = Field(foreign_key="scenariomodeldb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="extra_funcs")
    scenario_model: "ScenarioModelDB" = Relationship(back_populates="extra_funcs")


class _DiscreteRepresentation(SQLModel):
    """Helper class to override the fields of nested and list types, and Paths."""

    non_dominated: bool = Field(default=False)
    variable_values: dict[str, list[VariableType]] = Field(sa_column=Column(JSON))
    objective_values: dict[str, list[float]] = Field(sa_column=Column(JSON))


_DiscreteRepresentationDB = from_pydantic(
    DiscreteRepresentation,
    "_DiscreteRepresentation",
    base_model=_DiscreteRepresentation,
)


class DiscreteRepresentationDB(_DiscreteRepresentationDB, table=True):
    """The SQLModel equivalent to `DiscreteRepresentation`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="discrete_representation")


class _Simulator(SQLModel):
    """Helper class to override the fields of nested and list types, and Paths."""

    file: Path | None = Field(sa_column=Column(PathOrUrlType), default=None)
    url: Url | None = Field(sa_column=Column(PathOrUrlType), default=None)
    parameter_options: dict | None = Field(sa_column=Column(JSON), default=None)


_SimulatorDB = from_pydantic(
    Simulator,
    "_SimulatorDB",
    union_type_conversions={
        str | None: str | None,
        Path | None: PathOrUrlType | None,
        Url | None: PathOrUrlType | None,
    },
    base_model=_Simulator,
)


class SimulatorDB(_SimulatorDB, table=True):
    """The SQLModel equivalent to `Simulator`."""

    id: int | None = Field(primary_key=True, default=None)
    problem_id: int | None = Field(foreign_key="problemdb.id", default=None)

    # Back populates
    problem: ProblemDB | None = Relationship(back_populates="simulators")
