"""Progressive discovery for currently available Asset operations."""

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Literal

from pydantic import MISSING, Field, RootModel, field_validator, model_validator

from ...domain.equipment import normalize_search_name_key
from ...schemas.assets import (
    AssetDeletionImpactRecord,
    AssetDeletionReceiptRecord,
    AssetDetailRecord,
    AssetFileMatchRecord,
    AssetPageQueryInput,
    AssetReferencePageResponse,
    AssetSearchPageQueryInput,
    AssetSourcePageResponse,
    AssetStatisticsQueryInput,
    AssetStatisticsResponse,
    AssetSummaryRecord,
    FrameDeletionImpactRecord,
    FrameDeletionReceiptRecord,
    FrameExclusionChangeRecord,
    ManagedFilePageResponse,
    OpenFolderResult,
    ResolvedAssetFilesRecord,
)
from ...schemas.equipment_common import EquipmentProfileNameValue
from ...schemas.media import AcceptedMediaOperation, AssetRepairPreviewRecord
from ...schemas.schema_models import ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue
from ...services import LibraryServiceRegistry
from ...services.media.access import open_asset_folder, resolve_media_files
from ...services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from ...services.media.frame_deletion import delete_managed_frame, read_frame_deletion_impact
from ...services.media.repair import restore_managed_media_file
from ..discovery import PublicOperationDefinition, validate_input_model
from . import construct_storage_operation, resolve_equipment_selector_names
from .assets_inputs import (
    AssetDeleteInput,
    AssetFileRepairInput,
    AssetFilesInput,
    AssetFrameDeleteInput,
    AssetFrameInput,
    AssetFrameTarget,
    AssetIdInput,
    AssetProvenanceInput,
    AssetReadTarget,
    AssetReferencesInput,
    AssetUpdateInput,
)
from .media import build_media_operations

if TYPE_CHECKING:
    from ...app import AstroPhotoApplication

OPERATION_CATEGORY_NAME = "assets"
OPERATION_DESCRIPTION_TEXT = "Find and manage registered astronomical images, sequences and videos."


class AssetRepairResult(RootModel[AssetRepairPreviewRecord | AcceptedMediaOperation]):
    """Preserve either a repair preview or an accepted operation receipt."""


class AssetNamedFilterInput(ProtocolInputModel):
    """Accept exact equipment-name selectors shared by asset queries."""

    camera_profile_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="camera")
    primary_optics_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="primary_optics")
    equipment_setup_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="equipment_setup")
    filter_profile_names: list[EquipmentProfileNameValue] | MISSING = Field(default=MISSING, alias="filters")

    @field_validator("filter_profile_names")
    @classmethod
    def validate_unique_filters(cls, filter_profile_values: list[str]) -> list[str]:
        """Reject empty filter lists and duplicate normalized names.

        Args:
            filter_profile_values: Submitted filter profile names.

        Returns:
            The original distinct filter name list.

        Raises:
            ValueError: If the list is empty or contains normalized duplicates.
        """
        if not filter_profile_values or len({normalize_search_name_key(requested_filter_name) for requested_filter_name in filter_profile_values}) != len(
            filter_profile_values
        ):
            raise ValueError("Choose one or more distinct filters")
        return filter_profile_values

    @model_validator(mode="after")
    def validate_exclusive_names(self):
        """Reject simultaneous name and numeric identifier selectors."""
        selector_identifier_fields = {
            "camera_profile_name": "camera_profile_identifier",
            "primary_optics_name": "primary_optics_id",
            "equipment_setup_name": "equipment_setup_id",
            "filter_profile_names": "filter_profile_identifiers",
        }
        for selector_field_name, exclusive_identifier_field in selector_identifier_fields.items():
            if selector_field_name in self.model_fields_set and exclusive_identifier_field in self.model_fields_set:
                raise ValueError(f"Provide {selector_field_name} or {exclusive_identifier_field}, not both")
        return self

    def resolve_query_input(
        self,
        library_service_registry: LibraryServiceRegistry,
        query_input_model: type[AssetPageQueryInput] | type[AssetStatisticsQueryInput],
    ):
        """Resolve submitted names and return a validated shared asset query.

        Args:
            library_service_registry: Active library services for name lookup.
            query_input_model: Shared asset query model selected by the operation.

        Returns:
            This input when no equipment names were submitted, otherwise a resolved query model.
        """
        resolved_equipment_identifiers = resolve_equipment_selector_names(
            library_service_registry.asset_record_service.database_transaction_manager,
            camera_profile_name=self.camera_profile_name,
            primary_optics_name=self.primary_optics_name,
            equipment_setup_name=self.equipment_setup_name,
            filter_profile_names=self.filter_profile_names,
            filter_public_field_name="filters",
        )
        if not resolved_equipment_identifiers:
            return self
        query_field_values = self.model_dump(include=set(query_input_model.model_fields), by_alias=True)
        return validate_input_model(
            query_input_model,
            {**query_field_values, **resolved_equipment_identifiers},
        )


class AssetSearchInput(AssetNamedFilterInput, AssetSearchPageQueryInput):
    """Accept filter, sorting and pagination inputs for asset search."""


class AssetStatisticsInput(AssetNamedFilterInput, AssetStatisticsQueryInput):
    """Accept shared asset filters and optional grouping for statistics."""


class ResolveFilesInput(ProtocolInputModel):
    """Identify an asset and optionally one frame for local path resolution."""

    target_asset_identifier: ResourceIdentifierValue = Field(alias="asset_id")
    managed_file_identifier: ResourceIdentifierValue | MISSING = Field(default=MISSING, alias="file_id")


class CompactAssetRecord(ProtocolOutputModel):
    """Expose compact asset fields used for selection before detailed reads."""

    asset_record_identifier: ResourceIdentifierValue = Field(alias="id")
    asset_display_name: str = Field(alias="name")
    asset_media_type: Literal["image", "sequence", "video"] = Field(alias="media_type")
    asset_file_count: int = Field(alias="file_count")
    asset_row_version: int = Field(alias="row_version")
    asset_search_match: AssetFileMatchRecord | None = Field(alias="match")


class AssetSearchPage(ProtocolOutputModel):
    """Return one page of asset search summaries or compact selections."""

    asset_search_items: list[CompactAssetRecord | AssetSummaryRecord] = Field(alias="items")
    matched_asset_count: int = Field(alias="total")
    next_page_cursor: str | None = Field(alias="next_cursor")


def build_domain_operations(
    application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]",
    *,
    operation_visibility_predicate: Callable[[], bool] = lambda: True,
    can_read_operation: Callable[[], bool] = lambda: True,
    can_write_operation: Callable[[], bool] = lambda: True,
) -> list[PublicOperationDefinition]:
    """Declare asset operations and their shared storage-backed handlers.

    Args:
        application_runtime_owner: Application runtime owning library storage.
        operation_visibility_predicate: Dynamic category visibility check.
        can_read_operation: Dynamic read permission check.
        can_write_operation: Dynamic write permission check.

    Returns:
        Declared asset and media operations for the catalog.
    """
    construct_domain_operation = partial(
        construct_storage_operation,
        application_runtime_owner,
        storage_operation_category=OPERATION_CATEGORY_NAME,
        operation_visibility_predicate=operation_visibility_predicate,
        can_read_operation=can_read_operation,
        can_write_operation=can_write_operation,
    )

    def query_asset_summaries(
        library_service_registry: LibraryServiceRegistry,
        validated_search_input: AssetSearchInput,
    ) -> ProtocolOutputModel:
        """Execute one validated asset search and project compact or summary rows.

        Args:
            library_service_registry: Active library services for the query.
            validated_search_input: Validated MCP asset search input.

        Returns:
            Asset search page in the requested view shape.
        """
        asset_summary_page = library_service_registry.asset_record_service.list_asset_summaries(
            validated_search_input.resolve_query_input(library_service_registry, AssetPageQueryInput)
        )
        if validated_search_input.search_view_mode == "summary":
            return AssetSearchPage(
                asset_search_items=asset_summary_page.page_item_records,
                matched_asset_count=asset_summary_page.total_item_count,
                next_page_cursor=asset_summary_page.next_page_cursor,
            )
        return AssetSearchPage(
            asset_search_items=[
                CompactAssetRecord(
                    asset_record_identifier=asset_summary_record.asset_record_identifier,
                    asset_display_name=asset_summary_record.asset_display_name,
                    asset_media_type=asset_summary_record.asset_media_type,
                    asset_file_count=asset_summary_record.asset_file_count,
                    asset_row_version=asset_summary_record.asset_row_version,
                    asset_search_match=asset_summary_record.file_match_record,
                )
                for asset_summary_record in asset_summary_page.page_item_records
            ],
            matched_asset_count=asset_summary_page.total_item_count,
            next_page_cursor=asset_summary_page.next_page_cursor,
        )

    return [
        construct_domain_operation(
            storage_operation_name="asset_search",
            storage_operation_description=(
                "Search assets with exact filters. Use compact results for selection and summary when comparing capture details."
            ),
            storage_operation_model=AssetSearchInput,
            operation_output_model=AssetSearchPage,
            storage_domain_action=query_asset_summaries,
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_statistics",
            storage_operation_description=("Count all assets matching the supplied filters. This is not paginated."),
            storage_operation_model=AssetStatisticsInput,
            operation_output_model=AssetStatisticsResponse,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.asset_record_service.report_asset_statistics(
                    validated_operation_input.resolve_query_input(
                        library_service_registry,
                        AssetStatisticsQueryInput,
                    )
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_get",
            storage_operation_description=(
                "Read one asset by integer ID or exact name. If the name is ambiguous, inspect candidates from asset_search."
            ),
            storage_operation_model=AssetReadTarget,
            operation_output_model=AssetDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.asset_record_service.read_asset_detail(validated_operation_input.asset_target_value)
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_files",
            storage_operation_description=(
                "Read an asset's files by asset ID and current parent version. Use start_position to locate a matching sequence frame."
            ),
            storage_operation_model=AssetFilesInput,
            operation_output_model=ManagedFilePageResponse,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.asset_record_service.read_asset_file_page(
                    validated_operation_input.target_asset_identifier,
                    validated_operation_input,
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_references",
            storage_operation_description="Read direct derived results by asset_id or exact name.",
            storage_operation_model=AssetReferencesInput,
            operation_output_model=AssetReferencePageResponse,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.asset_record_service.read_asset_reference_page(
                    validated_operation_input.asset_target_value,
                    validated_operation_input,
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_provenance",
            storage_operation_description=(
                "Read the asset's direct source records in order. This does not traverse a processing graph or read source files."
            ),
            storage_operation_model=AssetProvenanceInput,
            operation_output_model=AssetSourcePageResponse,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.asset_record_service.read_asset_provenance(
                    validated_operation_input.asset_target_value,
                    validated_operation_input,
                )
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_update",
            storage_operation_description=(
                "Update one asset by integer ID and expected version. Supply only intended field changes; use null to clear nullable fields."
            ),
            storage_operation_model=AssetUpdateInput,
            operation_output_model=AssetDetailRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.asset_record_service.update_asset_details(
                    validated_operation_input.target_asset_identifier,
                    validated_operation_input,
                )
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_set_frame_excluded",
            storage_operation_description=("Mark or restore a specific file in a sequence by asset ID, file ID and parent version."),
            storage_operation_model=AssetFrameInput,
            operation_output_model=FrameExclusionChangeRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: (
                library_service_registry.asset_record_service.set_frame_excluded(
                    validated_operation_input.target_asset_identifier,
                    validated_operation_input.managed_file_identifier,
                    validated_operation_input,
                )
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_resolve_files",
            storage_operation_description=(
                "Resolve verified managed files locally only with explicit user authorization. Omit file_id for all files."
            ),
            storage_operation_model=ResolveFilesInput,
            operation_output_model=ResolvedAssetFilesRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: resolve_media_files(
                library_service_registry.library_media_runtime,
                validated_operation_input.target_asset_identifier,
                None
                if validated_operation_input.managed_file_identifier is MISSING
                else validated_operation_input.managed_file_identifier,
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_open_folder",
            storage_operation_description=(
                "Open the registered asset folder on this host only when the user explicitly asks. The result does not expose a path."
            ),
            storage_operation_model=AssetIdInput,
            operation_output_model=OpenFolderResult,
            storage_domain_action=lambda library_service_registry, validated_operation_input: open_asset_folder(
                library_service_registry.library_media_runtime,
                validated_operation_input.target_asset_identifier,
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_deletion_impact",
            storage_operation_description=(
                "Check blockers and affected assets before deleting. Show the impact and obtain explicit user approval before asset_delete."
            ),
            storage_operation_model=AssetIdInput,
            operation_output_model=AssetDeletionImpactRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: read_asset_deletion_impact(
                library_service_registry.library_media_runtime,
                validated_operation_input.target_asset_identifier,
                operation_caller_scope="agent",
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_delete",
            storage_operation_description=(
                "Delete exactly the approved asset using its current version, impact confirmation and idempotency key. Never infer or widen the deletion scope."
            ),
            storage_operation_model=AssetDeleteInput,
            operation_output_model=AssetDeletionReceiptRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: delete_managed_asset(
                library_service_registry.library_media_runtime,
                validated_operation_input.target_asset_identifier,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_frame_deletion_impact",
            storage_operation_description=(
                "Check the effect of deleting one selected sequence file. If it is the last frame, use the whole-asset deletion flow instead."
            ),
            storage_operation_model=AssetFrameTarget,
            operation_output_model=FrameDeletionImpactRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: read_frame_deletion_impact(
                library_service_registry.library_media_runtime,
                validated_operation_input.target_asset_identifier,
                validated_operation_input.managed_file_identifier,
                operation_caller_scope="agent",
            ),
            is_read_only=True,
        ),
        construct_domain_operation(
            storage_operation_name="asset_delete_frame",
            storage_operation_description=(
                "Delete one frame only after the user approves the displayed impact. Use the confirmed asset ID, file ID, current parent version and fresh confirmation."
            ),
            storage_operation_model=AssetFrameDeleteInput,
            operation_output_model=FrameDeletionReceiptRecord,
            storage_domain_action=lambda library_service_registry, validated_operation_input: delete_managed_frame(
                library_service_registry.library_media_runtime,
                validated_operation_input.target_asset_identifier,
                validated_operation_input.managed_file_identifier,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
        construct_domain_operation(
            storage_operation_name="asset_repair",
            storage_operation_description=(
                "Check a user-selected replacement for a missing file. After explicit approval, repeat with the returned confirmation and same key. Matching layout does not prove identical content."
            ),
            storage_operation_model=AssetFileRepairInput,
            operation_output_model=AssetRepairResult,
            storage_domain_action=lambda library_service_registry, validated_operation_input: restore_managed_media_file(
                library_service_registry.library_media_runtime,
                validated_operation_input.target_asset_identifier,
                validated_operation_input.managed_file_identifier,
                validated_operation_input,
                operation_caller_scope="agent",
            ),
            is_read_only=False,
        ),
    ] + build_media_operations(
        application_runtime_owner,
        operation_visibility_predicate=operation_visibility_predicate,
        can_read_operation=can_read_operation,
        can_write_operation=can_write_operation,
    )
