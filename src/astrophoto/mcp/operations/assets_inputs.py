"""Flat MCP arguments for Asset operations."""

from typing import Self

from pydantic import MISSING, Field, model_validator
from pydantic_core import PydanticCustomError

from ...schemas.assets import (
    AssetDeletionInput,
    AssetDisplayNameValue,
    AssetFilePageQueryInput,
    AssetFramePatchInput,
    AssetMetadataPatchInput,
    AssetRelationPageQueryInput,
    AssetSourcePageQueryInput,
)
from ...schemas.media import AssetExportRequestInput
from ...schemas.media import AssetRepairInput as RepairRequestInput
from ...schemas.schema_models import ProtocolInputModel, ResourceIdentifierValue


class AssetReadTarget(
    ProtocolInputModel,
    json_schema_extra={"oneOf": [{"required": ["asset_id"]}, {"required": ["name"]}]},
):
    """Select an asset read target by either integer identifier or exact name."""

    target_asset_identifier: ResourceIdentifierValue | MISSING = Field(default=MISSING, alias="asset_id")
    target_asset_name: AssetDisplayNameValue | MISSING = Field(default=MISSING, alias="name")

    @model_validator(mode="after")
    def validate_read_target(self) -> Self:
        """Require exactly one of asset_id or name."""
        if (self.target_asset_identifier is MISSING) == (self.target_asset_name is MISSING):
            validation_reason_code = "target_required" if self.target_asset_identifier is MISSING else "target_exclusive"
            raise PydanticCustomError(
                validation_reason_code,
                "Provide exactly one of asset_id or name",
                {"related_fields": ("asset_id", "name")},
            )
        return self

    @property
    def asset_target_value(self) -> int | str:
        """Return the selected asset identifier or exact name."""
        if self.target_asset_identifier is not MISSING:
            return self.target_asset_identifier
        assert self.target_asset_name is not MISSING
        return self.target_asset_name


class AssetFilesInput(AssetFilePageQueryInput):
    """Request one page of files for a selected asset."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")


class AssetIdInput(ProtocolInputModel):
    """Identify one asset by its integer identifier."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")


class AssetFrameTarget(ProtocolInputModel):
    """Identify one sequence frame by asset and file identifiers."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")


class AssetReferencesInput(AssetRelationPageQueryInput, AssetReadTarget):
    """Request derived asset references for a declared read target."""

    pass


class AssetProvenanceInput(AssetSourcePageQueryInput, AssetReadTarget):
    """Request direct source provenance for a declared read target."""

    pass


class AssetUpdateInput(AssetMetadataPatchInput):
    """Apply a declared asset patch to one integer asset identifier."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")


class AssetFrameInput(AssetFramePatchInput):
    """Apply a declared sequence-frame patch to one asset file."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")


class AssetDeleteInput(AssetDeletionInput):
    """Delete one explicitly confirmed asset."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")


class AssetFrameDeleteInput(AssetDeletionInput):
    """Delete one explicitly confirmed sequence frame."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")


class AssetFileRepairInput(RepairRequestInput):
    """Request repair of one registered asset file."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    managed_file_identifier: ResourceIdentifierValue = Field(alias="file_id")


class AssetExportInput(AssetExportRequestInput):
    """Request an export of one registered asset."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
