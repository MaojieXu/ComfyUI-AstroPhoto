"""Logical project folders and live asset references."""

from typing import Literal, Self

from pydantic import MISSING, model_validator

from .assets import OffsetTimestamp
from .common import InputModel, OutputModel, ResourceId, SortDirection
from .equipment_common import Notes, ProfileName, RowVersion
from .organization import Browse, Summary


class ProjectQuery(Browse):
    sort: Literal["created", "updated", "name", "asset_count"] = "updated"
    direction: SortDirection = "desc"
    created_from: OffsetTimestamp | MISSING = MISSING
    created_before: OffsetTimestamp | MISSING = MISSING
    updated_from: OffsetTimestamp | MISSING = MISSING
    updated_before: OffsetTimestamp | MISSING = MISSING
    has_assets: bool | MISSING = MISSING

    @model_validator(mode="after")
    def valid_ranges(self) -> Self:
        for start, end in ((self.created_from, self.created_before), (self.updated_from, self.updated_before)):
            if start is not MISSING and end is not MISSING and start >= end:
                raise ValueError("The start must precede the exclusive end")
        return self


class ProjectCreate(InputModel):
    name: ProfileName
    notes: Notes = None


class Version(InputModel):
    expected_version: RowVersion


class ProjectUpdate(Version):
    name: ProfileName | MISSING = MISSING
    notes: Notes | MISSING = MISSING


class FolderUpdate(Version):
    name: ProfileName


class FolderCreate(FolderUpdate):
    parent_id: ResourceId


class Folder(OutputModel):
    id: ResourceId
    parent_id: ResourceId | None
    name: str
    asset_count: int


class ProjectDetail(Summary):
    root_folder_id: ResourceId
    folders: list[Folder]


class ProjectDeleted(OutputModel):
    id: ResourceId
    removed_count: int


class FolderChanged(OutputModel):
    folder_id: ResourceId
    row_version: RowVersion
    removed_count: int = 0
    removed_folder_count: int = 0


class AddAssets(Version):
    asset_ids: list[ResourceId]

    @model_validator(mode="after")
    def validate_source(self) -> Self:
        if not self.asset_ids or len(set(self.asset_ids)) != len(self.asset_ids):
            raise ValueError("Select distinct assets")
        return self


class AssetsAdded(OutputModel):
    added_count: int
    skipped_count: int
    row_version: RowVersion
