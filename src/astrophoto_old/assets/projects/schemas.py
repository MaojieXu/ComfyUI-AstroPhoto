"""HTTP inputs and result variants for logical project trees."""

from typing import Annotated, Literal

from pydantic import (
    MISSING, AfterValidator, ConfigDict, Discriminator, Field, SkipValidation, StringConstraints, Tag,
    ValidationError, model_validator,
)

from ...api.contract import CanonicalId, ExpectedRevision, IdPath, InputModel, OutputModel, QueryModel
from ...core.errors import StorageError
from ..catalog.schemas import CatalogResource
from ..pagination import PageLimit, SortOrder
from .tree import valid_segment

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
NodeName = Annotated[Name, AfterValidator(valid_segment)]
LogicalPath = Annotated[str, StringConstraints(pattern=r"^/")]
AssetKind = Literal["subframe_collection", "video", "image_result"]


class NameFilters(QueryModel):
    q: str | None = None
    exact_name: str | None = None


Cursor = CanonicalId | Literal[""] | None


class ProjectListQuery(NameFilters):
    # A name selects NamedProjectQuery even though the list parser ignores extra keys.
    model_config = ConfigDict(json_schema_extra={"not": {"required": ["name"]}})

    sort: SortOrder | None = None
    after: Cursor = None
    limit: PageLimit = 100


class ProjectViewQuery(NameFilters):
    path: str | None = Field(default=None, description="Absolute logical node path when reading a subtree.")
    view: str | None = Field(default=None, description=(
        "Use summary, node, children, descendants or impact to select a project view."
    ))
    # A path can resolve to a folder page or to a single resource; only the former consumes paging.
    sort: SkipValidation[SortOrder | None] = None
    after: SkipValidation[Cursor] = None
    limit: SkipValidation[PageLimit] = 100
    expected_project_id: CanonicalId | None = None
    expected_node_id: CanonicalId | None = None
    expected_node_revision: int | None = None

    def folder_page(self):
        supplied = self.model_fields_set.intersection(ProjectListQuery.model_fields)
        try:
            return ProjectListQuery.model_validate({key: getattr(self, key) for key in supplied})
        except ValidationError as exc:
            raise StorageError("INVALID_REQUEST") from exc


class NamedProjectQuery(ProjectViewQuery):
    name: Name


def _lookup_mode(value):
    named = "name" in value if isinstance(value, dict) else isinstance(value, NamedProjectQuery)
    return "name" if named else "list"


ProjectQuery = Annotated[
    Annotated[ProjectListQuery, Tag("list")] | Annotated[NamedProjectQuery, Tag("name")],
    Discriminator(_lookup_mode),
]


class NodePath(IdPath):
    node_id: CanonicalId


class CreateProject(InputModel):
    name: Name
    notes: Notes | None = None


class UpdateProject(InputModel):
    name: Name | MISSING = MISSING
    notes: Notes | None = None
    revision: ExpectedRevision | MISSING = MISSING


class CreateFolders(InputModel):
    paths: list[LogicalPath] = Field(min_length=1, max_length=1000)


class NodeFields(InputModel):
    name: NodeName | MISSING = MISSING
    parent_id: str | None = None
    parent_path: LogicalPath | MISSING = MISSING

    @model_validator(mode="after")
    def single_parent_selector(self):
        if {"parent_path", "parent_id"} <= self.model_fields_set:
            raise ValueError("Choose one parent selector")
        return self


class CreateFolder(NodeFields):
    kind: Literal["folder"]
    name: NodeName
    resource_id: None = None


class CreateReference(NodeFields):
    kind: AssetKind
    resource_id: CanonicalId


CreateNode = Annotated[CreateFolder | CreateReference, Field(discriminator="kind")]


class UpdateNode(NodeFields):
    revision: ExpectedRevision | MISSING = MISSING


class AssetReference(InputModel):
    kind: AssetKind | None = None
    resource_id: CanonicalId | None = None
    resource_name: Name | None = None
    name: NodeName | MISSING = MISSING

    @model_validator(mode="after")
    def resource_selector(self):
        if (self.resource_id is None) == (self.resource_name is None):
            raise ValueError("Choose one resource selector")
        if self.resource_id is not None and self.kind is None:
            raise ValueError("A resource ID requires its kind")
        return self


class AddReferences(InputModel):
    parent_path: LogicalPath
    assets: list[AssetReference] = Field(min_length=1, max_length=100)


class ProjectResult(OutputModel):
    # Exact result shapes distinguish each project view in the response union.
    model_config = ConfigDict(extra="forbid")


class ProjectRecord(ProjectResult):
    id: CanonicalId
    name: str
    notes: str | None
    revision: int
    created_at_utc: str
    updated_at_utc: str


class NodeRecord(ProjectResult):
    id: CanonicalId
    project_id: CanonicalId
    parent_id: CanonicalId | None
    name: str
    revision: int


class FolderRecord(NodeRecord):
    kind: Literal["folder"]
    resource_id: None


class ReferenceRecord(NodeRecord):
    kind: AssetKind
    resource_id: CanonicalId
    resource_name: str
    asset_type: Literal["subframe_collection", "video", "image_result", "master_frame"]


ProjectNode = Annotated[FolderRecord | ReferenceRecord, Field(discriminator="kind")]


class DescendantFolder(FolderRecord):
    parent_path: str


class DescendantReference(ReferenceRecord):
    parent_path: str


Descendant = Annotated[DescendantFolder | DescendantReference, Field(discriminator="kind")]


class ProjectPage(ProjectResult):
    items: list[ProjectRecord]
    total: int
    next: CanonicalId | None


class Summary(ProjectResult):
    project: ProjectRecord


class Nodes(ProjectResult):
    items: list[ProjectNode]


class Impact(ProjectResult):
    affected_folders: int
    affected_references: int
    impact_token: str


class TargetImpact(Impact):
    """Keep the inspected node identity in the host confirmation record."""

    node_id: CanonicalId | None


class UpdatedFolder(FolderRecord):
    path: LogicalPath


class UpdatedReference(ReferenceRecord):
    path: LogicalPath


UpdatedNode = Annotated[UpdatedFolder | UpdatedReference, Field(discriminator="kind")]


class Tree(Summary, Nodes, Impact):
    pass


class NodePage(Summary, Nodes):
    target: FolderRecord | None
    total: int
    next: CanonicalId | None


class DescendantPage(Summary):
    target: FolderRecord | None
    items: list[Descendant]
    total: int
    next: CanonicalId | None


class NodeDetails(ProjectResult):
    node: ProjectNode


class ReferenceDetails(Summary):
    node: ReferenceRecord
    resource: CatalogResource


class Removal(Impact):
    id: CanonicalId
    deleted: Literal[True]


class RemovedTarget(Removal):
    """Carry the pre-deletion path to the caller."""

    path: LogicalPath


ProjectView = Summary | Tree | NodePage | DescendantPage | Impact | NodeDetails | ReferenceDetails


class DeleteRequest(InputModel):
    expected_impact: str | None = None
