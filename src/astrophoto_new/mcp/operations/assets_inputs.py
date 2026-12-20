"""Flat MCP arguments for Asset operations."""

from typing import Self

from pydantic import MISSING, ConfigDict, model_validator
from pydantic_core import PydanticCustomError

from ...schemas.assets import (
    AssetName,
    AssetPatch,
    DeleteInput,
    FileQuery,
    FramePatch,
    RelationQuery,
    SourceQuery,
)
from ...schemas.common import InputModel, ResourceId
from ...schemas.media import ExportInput, RepairInput


class AssetReadTarget(InputModel):
    model_config = ConfigDict(json_schema_extra={"oneOf": [{"required": ["asset_id"]}, {"required": ["name"]}]})

    asset_id: ResourceId | MISSING = MISSING
    name: AssetName | MISSING = MISSING

    @model_validator(mode="after")
    def require_target(self) -> Self:
        if (self.asset_id is MISSING) == (self.name is MISSING):
            reason = "target_required" if self.asset_id is MISSING else "target_exclusive"
            raise PydanticCustomError(reason, "Provide exactly one of asset_id or name", {"related_fields": ("asset_id", "name")})
        return self

    @property
    def target(self) -> int | str:
        if self.asset_id is not MISSING:
            return self.asset_id
        assert self.name is not MISSING
        return self.name


class AssetFilesArguments(FileQuery):
    asset_id: ResourceId


class AssetIdInput(InputModel):
    asset_id: ResourceId


class AssetFrameTarget(InputModel):
    asset_id: ResourceId
    file_id: ResourceId


class AssetReferencesArguments(RelationQuery, AssetReadTarget):
    pass


class AssetProvenanceArguments(SourceQuery, AssetReadTarget):
    pass


class AssetUpdateArguments(AssetPatch):
    asset_id: ResourceId


class AssetFrameArguments(FramePatch):
    asset_id: ResourceId
    file_id: ResourceId


class AssetDeleteArguments(DeleteInput):
    asset_id: ResourceId


class AssetFrameDeleteArguments(DeleteInput):
    asset_id: ResourceId
    file_id: ResourceId


class AssetRepairArguments(RepairInput):
    asset_id: ResourceId
    file_id: ResourceId


class AssetExportArguments(ExportInput):
    asset_id: ResourceId
