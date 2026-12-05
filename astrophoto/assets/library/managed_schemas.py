"""Deletion contracts shared by file records, catalog resources and individual subframes."""

from typing import Literal

from pydantic import Field, JsonValue, MISSING

from ...api.contract import ExpectedRevision, InputModel, OutputModel


class DeleteRequest(InputModel):
    revision: ExpectedRevision | MISSING = MISSING
    impact_revision: JsonValue = Field(
        default=None,
        description="Use the impact_revision string from the current deletion-impact response. "
                    "A different token returns a revision conflict with the updated impact.",
    )


class ProjectReference(OutputModel):
    id: str
    project: str
    name: str
    revision: int


class CalibrationReference(OutputModel):
    collection_id: str
    collection: str | None
    master_id: str
    master: str | None


class CollectionSource(OutputModel):
    id: str
    name: str
    kind: Literal["calibration_masters", "image_results"]
    revision: int


class FileSource(OutputModel):
    id: str
    name: str | None
    field: Literal["source_asset_id", "calibration_source_asset_id", "source_collection_id"]
    revision: int


class AffectedFile(OutputModel):
    asset_id: str
    workspace_id: str
    relative_key: str
    identity: list[int] | MISSING = MISSING
    present: bool | MISSING = MISSING
    blocked: str | MISSING = MISSING


class DeletionImpact(OutputModel):
    kind: Literal["asset", "subframe_collection", "video", "image_result", "calibration_master"]
    id: str
    member_id: str | None
    name: str
    revision: int | None
    asset_ids: list[str]
    projects: list[ProjectReference]
    calibration_bindings: list[CalibrationReference]
    sources: list[CollectionSource | FileSource]
    files: list[AffectedFile]
    has_associations: bool
    impact_revision: str


class AssociationCounts(OutputModel):
    projects: int
    calibration_bindings: int
    sources: int


class DeletionReceipt(OutputModel):
    id: str
    deleted: Literal[True]
    removed_asset_ids: list[str]
    deleted_files: list[str]
    removed_associations: AssociationCounts
    cleanup_pending: bool
