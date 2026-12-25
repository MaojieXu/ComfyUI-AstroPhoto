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
from ...schemas.schema_models import InputModel, ResourceId
from ...schemas.media import ExportInput, RepairInput


class AssetReadTarget(InputModel):
    """Select an asset read target by either integer identifier or exact name."""

    model_config = ConfigDict(json_schema_extra={"oneOf": [{"required": ["asset_id"]}, {"required": ["name"]}]})

    asset_id: ResourceId | MISSING = MISSING
    name: AssetName | MISSING = MISSING

    @model_validator(mode="after")
    def validate_read_target(self) -> Self:
        """Require exactly one of asset_id or name."""
        if (self.asset_id is MISSING) == (self.name is MISSING):
            validation_reason_code = "target_required" if self.asset_id is MISSING else "target_exclusive"
            raise PydanticCustomError(
                validation_reason_code,
                "Provide exactly one of asset_id or name",
                {"related_fields": ("asset_id", "name")},
            )
        return self

    @property
    def asset_target_value(self) -> int | str:
        """Return the selected asset identifier or exact name."""
        if self.asset_id is not MISSING:
            return self.asset_id
        assert self.name is not MISSING
        return self.name


class AssetFilesInput(FileQuery):
    """Request one page of files for a selected asset."""

    asset_id: ResourceId


class AssetIdInput(InputModel):
    """Identify one asset by its integer identifier."""

    asset_id: ResourceId


class AssetFrameTarget(InputModel):
    """Identify one sequence frame by asset and file identifiers."""

    asset_id: ResourceId
    file_id: ResourceId


class AssetReferencesInput(RelationQuery, AssetReadTarget):
    """Request derived asset references for a declared read target."""

    pass


class AssetProvenanceInput(SourceQuery, AssetReadTarget):
    """Request direct source provenance for a declared read target."""

    pass


class AssetUpdateInput(AssetPatch):
    """Apply a declared asset patch to one integer asset identifier."""

    asset_id: ResourceId


class AssetFrameInput(FramePatch):
    """Apply a declared sequence-frame patch to one asset file."""

    asset_id: ResourceId
    file_id: ResourceId


class AssetDeleteInput(DeleteInput):
    """Delete one explicitly confirmed asset."""

    asset_id: ResourceId


class AssetFrameDeleteInput(DeleteInput):
    """Delete one explicitly confirmed sequence frame."""

    asset_id: ResourceId
    file_id: ResourceId


class AssetRepairInput(RepairInput):
    """Request repair of one registered asset file."""

    asset_id: ResourceId
    file_id: ResourceId


class AssetExportInput(ExportInput):
    """Request an export of one registered asset."""

    asset_id: ResourceId
