"""Database-backed Asset queries and metadata updates."""

from dataclasses import dataclass

from pydantic import MISSING
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from ...core.receipts import CommittedWriteReceipt
from ...database.connection.transactions import DatabaseChangeScope, DatabaseTransactionManager
from ...database.models.assets import ManagedFileRecord, MediaAssetRecord
from ...database.repositories.assets import (
    calculate_asset_statistics,
    find_asset_records_by_name,
    get_asset_file,
    get_asset_record,
    list_asset_files,
    list_asset_items,
    list_asset_references,
    list_asset_sources,
)
from ...database.repositories.equipment.devices import get_devices_by_ids
from ...domain.assets import is_master_role_allowed
from ...domain.equipment import normalize_search_name_key
from ...schemas.assets import (
    AssetDetailRecord,
    AssetFilePageQueryInput,
    AssetFilterInput,
    AssetFramePatchInput,
    AssetMetadataPatchInput,
    AssetPageQueryInput,
    AssetPageResponse,
    AssetReferencePageResponse,
    AssetReferenceRecord,
    AssetRelationPageQueryInput,
    AssetSourcePageQueryInput,
    AssetSourcePageResponse,
    AssetSourceSummaryRecord,
    AssetStatisticsQueryInput,
    AssetStatisticsResponse,
    AssetStatisticsTotalsRecord,
    FileConversionRecord,
    FilterStatisticsGroupRecord,
    FrameExclusionChangeRecord,
    FrameRoleStatisticsRecord,
    ManagedFileMediaMetadata,
    ManagedFilePageResponse,
    ManagedFileSummaryRecord,
)
from ...storage.media import ManagedMediaPaths
from ...storage.media import reading as managed_file_reader
from .equipment import apply_equipment_change
from .projections import (
    _project_asset_detail,
    _project_asset_summary,
    _project_statistics_values,
)
from .rename import AssetRenameTransaction
from .tokens import AssetTokenManager


def _create_asset_not_found_error() -> AstroPhotoError:
    """Create the standard error for a missing asset or managed file."""
    return AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)


def _resolve_asset_record(database_read_session: Session, target_asset_selector: int | str) -> MediaAssetRecord:
    """Resolve one asset by strict integer ID or unique normalized name.

    Args:
        database_read_session: Active session used to load the target asset.
        target_asset_selector: Positive integer identifier or exact asset name.

    Returns:
        Unique persistent asset row selected by the caller.

    Raises:
        AstroPhotoError: If no asset matches or the name identifies multiple assets.
    """
    if isinstance(target_asset_selector, int) and not isinstance(target_asset_selector, bool):
        matched_asset_record = get_asset_record(database_read_session, target_asset_selector)
        if matched_asset_record is None:
            raise _create_asset_not_found_error()
        return matched_asset_record
    normalized_name_key = normalize_search_name_key(target_asset_selector)
    matching_name_records = find_asset_records_by_name(database_read_session, normalized_name_key, 4)
    if matching_name_records.matched_record_count == 0:
        raise _create_asset_not_found_error()
    if matching_name_records.matched_record_count != 1:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST,
            public_error_details={
                "reason": "ambiguous_name",
                "candidates": [
                    {
                        "id": candidate_asset_record.media_asset_id,
                        "media_type": candidate_asset_record.asset_media_type,
                        "name": candidate_asset_record.media_asset_name,
                    }
                    for candidate_asset_record in matching_name_records.page_item_records
                ],
            },
        )
    return matching_name_records.page_item_records[0]


def _calculate_excluded_file_count(database_read_session: Session, target_asset_id: int) -> int:
    """Count excluded registered files for one asset in the caller's transaction."""
    return (
        database_read_session.scalar(
            select(func.count())
            .select_from(ManagedFileRecord)
            .where(
                ManagedFileRecord.media_asset_id == target_asset_id,
                ManagedFileRecord.is_file_excluded.is_(True),
            )
        )
        or 0
    )


def _project_frame_change(
    target_asset_id: int,
    target_file_id: int,
    managed_asset_record: MediaAssetRecord,
    managed_file_record: ManagedFileRecord,
    excluded_file_count: int,
) -> FrameExclusionChangeRecord:
    """Project the current exclusion state and count for one sequence frame.

    Args:
        target_asset_id: Parent sequence identifier.
        target_file_id: Managed file identifier within the sequence.
        managed_asset_record: Current parent row supplying its version.
        managed_file_record: Current file row supplying its exclusion flag.
        excluded_file_count: Current aggregate excluded count for the parent.

    Returns:
        Public frame change using one consistent database state.
    """
    return FrameExclusionChangeRecord(
        asset_record_identifier=target_asset_id,
        managed_file_identifier=target_file_id,
        asset_row_version=managed_asset_record.asset_row_version,
        is_frame_excluded=managed_file_record.is_file_excluded,
        excluded_file_count=excluded_file_count,
    )


@dataclass(frozen=True, slots=True)
class AssetLibraryService:
    """Read and update library assets through versioned database transactions."""

    database_transaction_manager: DatabaseTransactionManager
    asset_token_manager: AssetTokenManager
    managed_media_paths: ManagedMediaPaths

    def list_asset_summaries(self, asset_page_query: AssetPageQueryInput) -> AssetPageResponse:
        """Read one keyset-paginated page of asset summaries.

        Args:
            asset_page_query: Validated filters, ordering, page size, and continuation.

        Returns:
            Matching asset summaries with total count and next continuation.
        """
        page_start_key = self.asset_token_manager.decode_list_cursor(
            asset_page_query,
            asset_page_query.after_page_cursor,
        )
        with self.database_transaction_manager.open_read_session() as database_read_session:
            asset_record_page = list_asset_items(
                database_read_session,
                asset_page_query,
                asset_sort_field=asset_page_query.sort_field_name,
                asset_sort_direction=asset_page_query.sort_direction_value,
                asset_page_key=page_start_key,
                maximum_item_count=asset_page_query.maximum_item_count,
            )
            projected_asset_summaries = []
            for asset_list_item in asset_record_page.page_item_records:
                projected_asset_summary = _project_asset_summary(
                    asset_list_item.selected_asset_record,
                    asset_list_item.registered_file_count,
                    asset_list_item.excluded_file_count,
                    asset_list_item.matched_file_record,
                    asset_list_item.has_matrix_format,
                )
                projected_asset_summaries.append(projected_asset_summary)
            return AssetPageResponse(
                page_item_records=projected_asset_summaries,
                total_item_count=asset_record_page.matched_record_count,
                next_page_cursor=self.asset_token_manager.encode_list_cursor(
                    asset_page_query,
                    asset_record_page.next_page_cursor,
                ),
            )

    def read_asset_detail(self, target_asset_selector: int | str) -> AssetDetailRecord:
        """Read one asset by identifier or unique normalized name.

        Args:
            target_asset_selector: Positive integer identifier or exact asset name.

        Returns:
            Public asset detail with current registered file aggregates.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            return _project_asset_detail(
                database_read_session,
                _resolve_asset_record(database_read_session, target_asset_selector),
            )

    def read_asset_file_page(
        self,
        target_asset_id: int,
        file_page_query: AssetFilePageQueryInput,
    ) -> ManagedFilePageResponse:
        """Read a versioned page of managed files registered to one asset.

        Args:
            target_asset_id: Parent asset identifier whose files are listed.
            file_page_query: Parent version, positioning mode, cursor, and page size.

        Returns:
            Managed file summaries with aggregate totals and next continuation.

        Raises:
            AstroPhotoError: If the parent is missing or its version no longer matches.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            managed_asset_record = get_asset_record(database_read_session, target_asset_id)
            if managed_asset_record is None:
                raise _create_asset_not_found_error()
            if managed_asset_record.asset_row_version != file_page_query.expected_asset_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            decoded_start_position = self.asset_token_manager.decode_scoped_cursor(
                "files",
                AssetFilterInput(),
                file_page_query.after_page_cursor,
                (target_asset_id, file_page_query.expected_asset_version),
            )
            file_record_page = list_asset_files(
                database_read_session,
                managed_asset_record,
                after_file_position=decoded_start_position,
                starting_file_position=(
                    None if file_page_query.start_file_position is MISSING else file_page_query.start_file_position
                ),
                maximum_item_count=file_page_query.maximum_item_count,
            )
            managed_file_summaries = []
            for managed_file_record in file_record_page.page_item_records:
                registered_read_state = managed_file_reader.inspect_file_presence(
                    self.managed_media_paths,
                    managed_asset_record.asset_media_type,
                    managed_asset_record.media_asset_name,
                    managed_file_record.managed_file_stored_filename,
                )
                managed_file_summaries.append(
                    ManagedFileSummaryRecord(
                        managed_file_identifier=managed_file_record.managed_file_id,
                        file_position_index=managed_file_record.managed_file_position,
                        file_display_name=managed_file_record.managed_file_original_filename,
                        stored_file_name=managed_file_record.managed_file_stored_filename,
                        stored_file_format=managed_file_record.managed_file_format,
                        file_size_bytes=managed_file_record.managed_file_size_bytes,
                        file_read_state_kind=registered_read_state,
                        media_metadata_record=ManagedFileMediaMetadata(
                            image_width_pixels=managed_file_record.image_width_pixels,
                            image_height_pixels=managed_file_record.image_height_pixels,
                            image_channel_count=managed_file_record.image_channel_count,
                            pixel_representation_kind=managed_file_record.managed_file_pixel_representation,
                            sample_bit_depth=managed_file_record.managed_file_bit_depth,
                            pixel_sample_type_name=managed_file_record.managed_file_sample_type,
                        ),
                        file_conversion_record=FileConversionRecord(
                            source_file_format=managed_file_record.managed_file_conversion.get(
                                "source_format", managed_file_record.managed_file_format
                            ),
                            conversion_method_name=managed_file_record.managed_file_conversion.get(
                                "conversion_method", "copy"
                            ),
                            decoder_program_name=managed_file_record.managed_file_conversion.get("decoder_name"),
                            decoder_program_version=managed_file_record.managed_file_conversion.get("decoder_version"),
                        ),
                        is_frame_excluded=(
                            managed_file_record.is_file_excluded
                            if managed_asset_record.asset_media_type == "sequence"
                            else MISSING
                        ),
                    )
                )
            return ManagedFilePageResponse(
                asset_record_identifier=target_asset_id,
                asset_row_version=file_record_page.asset_row_version,
                total_file_count=file_record_page.matched_record_count,
                excluded_file_count=file_record_page.excluded_file_count,
                managed_file_records=managed_file_summaries,
                next_page_cursor=self.asset_token_manager.encode_scoped_cursor(
                    "files",
                    AssetFilterInput(),
                    file_record_page.next_page_cursor,
                    (target_asset_id, file_page_query.expected_asset_version),
                ),
            )

    def read_asset_reference_page(
        self,
        target_asset_selector: int | str,
        relation_page_query: AssetRelationPageQueryInput,
    ) -> AssetReferencePageResponse:
        """Read one page of direct references for the requested relation.

        Args:
            target_asset_selector: Positive integer identifier or exact asset name.
            relation_page_query: Optional relation kind, continuation, and page size.

        Returns:
            Related asset summaries with counts and next continuation.

        Raises:
            AstroPhotoError: If the asset is missing or the relation is unavailable.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            managed_asset_record = _resolve_asset_record(database_read_session, target_asset_selector)
            selected_relation_kind = (
                "derived_result"
                if relation_page_query.relationship_kind_filter is MISSING
                else relation_page_query.relationship_kind_filter
            )
            decoded_start_identifier = self.asset_token_manager.decode_scoped_cursor(
                "references",
                AssetFilterInput(),
                relation_page_query.after_page_cursor,
                (managed_asset_record.media_asset_id, selected_relation_kind),
            )
            reference_record_page = list_asset_references(
                database_read_session,
                managed_asset_record.media_asset_id,
                selected_relation_kind,
                after_asset_id=decoded_start_identifier,
                maximum_item_count=relation_page_query.maximum_item_count,
            )
            if reference_record_page is None:
                raise AstroPhotoError(
                    ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "relation_not_available"}
                )
            projected_reference_items = [
                AssetReferenceRecord(
                    asset_relationship_kind=selected_relation_kind,
                    asset_record_identifier=related_asset_record.media_asset_id,
                    asset_display_name=related_asset_record.media_asset_name,
                )
                for related_asset_record in reference_record_page.page_item_records
            ]
            return AssetReferencePageResponse(
                asset_record_identifier=managed_asset_record.media_asset_id,
                asset_row_version=managed_asset_record.asset_row_version,
                reference_counts_by_relationship={
                    selected_relation_kind: reference_record_page.matched_record_count
                },
                asset_reference_records=projected_reference_items,
                total_reference_count=reference_record_page.matched_record_count,
                next_page_cursor=self.asset_token_manager.encode_scoped_cursor(
                    "references",
                    AssetFilterInput(),
                    reference_record_page.next_page_cursor,
                    (managed_asset_record.media_asset_id, selected_relation_kind),
                ),
            )

    def read_asset_provenance(
        self,
        target_asset_selector: int | str,
        source_page_query: AssetSourcePageQueryInput,
    ) -> AssetSourcePageResponse:
        """Read one ordered page of direct source records for an asset.

        Args:
            target_asset_selector: Positive integer identifier or exact asset name.
            source_page_query: Source position continuation and page size.

        Returns:
            Ordered source entries with current summaries or stored fallback facts.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            managed_asset_record = _resolve_asset_record(database_read_session, target_asset_selector)
            decoded_start_position = self.asset_token_manager.decode_scoped_cursor(
                "sources",
                AssetFilterInput(),
                source_page_query.after_page_cursor,
                (managed_asset_record.media_asset_id,),
            )
            source_record_page = list_asset_sources(
                database_read_session,
                managed_asset_record.media_asset_id,
                after_source_position=decoded_start_position,
                maximum_item_count=source_page_query.maximum_item_count,
            )
            source_asset_identifiers = [asset_source_record.source_asset_id for asset_source_record in source_record_page.page_item_records]
            current_source_assets_by_identifier = (
                {
                    current_source_asset.media_asset_id: current_source_asset
                    for current_source_asset in database_read_session.scalars(
                        select(MediaAssetRecord).where(MediaAssetRecord.media_asset_id.in_(source_asset_identifiers))
                    )
                }
                if source_asset_identifiers
                else {}
            )
            projected_provenance_items = []
            for asset_source_record in source_record_page.page_item_records:
                current_source_asset = current_source_assets_by_identifier.get(asset_source_record.source_asset_id)
                stored_source_summary = asset_source_record.asset_source_summary
                projected_provenance_items.append(
                    AssetSourceSummaryRecord(
                        source_position_index=asset_source_record.asset_source_position,
                        source_asset_id=asset_source_record.source_asset_id,
                        source_display_name=(
                            current_source_asset.media_asset_name
                            if current_source_asset is not None
                            else stored_source_summary["name"]
                        ),
                        source_media_type=(
                            current_source_asset.asset_media_type
                            if current_source_asset is not None
                            else stored_source_summary["media_type"]
                        ),
                        source_row_version=(
                            current_source_asset.asset_row_version
                            if current_source_asset is not None
                            else stored_source_summary["row_version"]
                        ),
                        is_source_deleted=(asset_source_record.is_source_deleted or current_source_asset is None),
                        source_file_id=(asset_source_record.source_file_id if asset_source_record.source_file_id is not None else MISSING),
                        source_frame_index=(
                            asset_source_record.asset_source_frame_index
                            if asset_source_record.asset_source_frame_index is not None
                            else MISSING
                        ),
                        time_offset_seconds=(
                            asset_source_record.source_offset_seconds if asset_source_record.source_offset_seconds is not None else MISSING
                        ),
                        workflow_reference_key=(
                            asset_source_record.asset_source_workflow_ref
                            if asset_source_record.asset_source_workflow_ref is not None
                            else MISSING
                        ),
                        external_reference_text=asset_source_record.asset_source_external_reference
                        if asset_source_record.asset_source_external_reference is not None
                        else MISSING,
                    )
                )
            return AssetSourcePageResponse(
                asset_record_identifier=managed_asset_record.media_asset_id,
                asset_source_records=projected_provenance_items,
                total_source_count=source_record_page.matched_record_count,
                next_page_cursor=self.asset_token_manager.encode_scoped_cursor(
                    "sources",
                    AssetFilterInput(),
                    source_record_page.next_page_cursor,
                    (managed_asset_record.media_asset_id,),
                ),
            )

    def report_asset_statistics(
        self,
        asset_statistics_query: AssetStatisticsQueryInput,
    ) -> AssetStatisticsResponse:
        """Aggregate current file and exposure facts under shared asset filters.

        Args:
            asset_statistics_query: Asset filters and optional grouping dimension.

        Returns:
            Overall totals and requested filter or frame-role groups.
        """
        with self.database_transaction_manager.open_read_session() as database_read_session:
            calculated_statistics_totals, statistics_group_rows = calculate_asset_statistics(
                database_read_session,
                asset_statistics_query,
                statistics_group_kind=(
                    None
                    if asset_statistics_query.statistics_grouping_kind is MISSING
                    else asset_statistics_query.statistics_grouping_kind
                ),
            )
            filter_device_identifiers = [
                statistics_group_row.filter_record_id
                for statistics_group_row in statistics_group_rows
                if statistics_group_row.filter_record_id is not None
            ]
            filter_devices_by_identifier = get_devices_by_ids(database_read_session, filter_device_identifiers)
            return AssetStatisticsResponse(
                statistics_totals_record=AssetStatisticsTotalsRecord(
                    **_project_statistics_values(calculated_statistics_totals)
                ),
                statistics_group_records=[
                    FrameRoleStatisticsRecord(
                        **_project_statistics_values(statistics_group_row),
                        asset_frame_type=statistics_group_row.asset_frame_type,
                        asset_role_kind=statistics_group_row.asset_role_kind,
                    )
                    if statistics_group_row.asset_role_kind is not None
                    else FilterStatisticsGroupRecord(
                        **_project_statistics_values(statistics_group_row),
                        filter_profile_identifier=statistics_group_row.filter_record_id,
                        filter_profile_name=(
                            filter_devices_by_identifier[statistics_group_row.filter_record_id].equipment_profile_name
                            if statistics_group_row.filter_record_id in filter_devices_by_identifier
                            else None
                        ),
                    )
                    for statistics_group_row in statistics_group_rows
                ],
            )

    def update_asset_details(
        self,
        target_asset_id: int,
        asset_patch_payload: AssetMetadataPatchInput,
    ) -> AssetDetailRecord | CommittedWriteReceipt:
        """Apply a versioned asset edit and coordinate any managed path changes.

        Args:
            target_asset_id: Asset identifier that must remain the same row.
            asset_patch_payload: Validated patch with expected version and explicit changes.

        Returns:
            Updated detail for a no-op or a committed receipt for a durable change.

        Raises:
            AstroPhotoError: If the asset is missing, stale, conflicting, or invalid.
            WriteUnconfirmedError: If rename recovery cannot determine database ownership.
        """
        prepared_rename_transaction: AssetRenameTransaction | None = None
        try:
            with self.database_transaction_manager.open_write_transaction() as database_write_transaction:
                managed_asset_record = get_asset_record(database_write_transaction.database_write_session, target_asset_id)
                if managed_asset_record is None:
                    raise _create_asset_not_found_error()
                if managed_asset_record.asset_row_version != asset_patch_payload.expected_asset_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                database_write_transaction.write_receipt_reference = {"resource_id": managed_asset_record.media_asset_id}
                if asset_patch_payload.asset_role_kind is not MISSING and not is_master_role_allowed(
                    managed_asset_record.asset_media_type,
                    asset_patch_payload.asset_role_kind,
                ):
                    raise AstroPhotoError(
                        ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "master_image_only"}
                    )
                previous_equipment_tuple = (
                    managed_asset_record.media_asset_camera_id,
                    managed_asset_record.primary_optics_id,
                    managed_asset_record.media_asset_filter_id,
                    managed_asset_record.equipment_setup_id,
                )
                changed_field_names = asset_patch_payload.model_fields_set - {
                    "expected_asset_version",
                    "equipment_association_basis",
                    "is_historical_capture",
                }
                if (
                    asset_patch_payload.asset_display_name is not MISSING
                    and asset_patch_payload.asset_display_name != managed_asset_record.media_asset_name
                ):
                    conflicting_asset_identifier = database_write_transaction.database_write_session.scalar(
                        select(MediaAssetRecord.media_asset_id)
                        .where(
                            MediaAssetRecord.asset_media_type == managed_asset_record.asset_media_type,
                            MediaAssetRecord.asset_name_key == normalize_search_name_key(
                                asset_patch_payload.asset_display_name
                            ),
                            MediaAssetRecord.media_asset_id != managed_asset_record.media_asset_id,
                        )
                        .limit(1)
                    )
                    if conflicting_asset_identifier is not None:
                        raise AstroPhotoError(
                            ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "asset_name_conflict"}
                        )
                    prepared_rename_transaction = AssetRenameTransaction.prepare_rename_intent(
                        database_write_transaction.database_write_session,
                        self.database_transaction_manager,
                        self.managed_media_paths,
                        managed_asset_record,
                        asset_patch_payload.asset_display_name,
                    )
                    prepared_rename_transaction.move_asset_directory(database_write_transaction.database_write_session)
                    managed_asset_record.media_asset_name = asset_patch_payload.asset_display_name
                    managed_asset_record.asset_name_key = normalize_search_name_key(
                        asset_patch_payload.asset_display_name
                    )
                for patch_field_name, asset_attribute_name in [
                    ("asset_notes_text", "media_asset_notes"),
                    ("asset_frame_type", "asset_frame_type"),
                    ("asset_role_kind", "media_asset_role"),
                    ("is_asset_calibrated", "is_asset_calibrated"),
                ]:
                    pending_field_value = getattr(asset_patch_payload, patch_field_name)
                    if pending_field_value is not MISSING:
                        setattr(
                            managed_asset_record,
                            asset_attribute_name,
                            pending_field_value,
                        )
                capture_field_patch = asset_patch_payload.capture_metadata_fields
                if capture_field_patch is not MISSING:
                    for asset_attribute_name, capture_field_name in (
                        ("media_asset_target", "capture_target_name"),
                        ("captured_at_utc", "captured_at_timestamp"),
                        ("asset_exposure_seconds", "exposure_duration_seconds"),
                        ("media_asset_gain", "sensor_gain_value"),
                        ("media_asset_offset", "sensor_offset_value"),
                        ("media_asset_iso", "sensitivity_iso_value"),
                        ("sensor_temperature_celsius", "sensor_temperature_celsius"),
                        ("sensor_binning_factor", "pixel_binning_factor"),
                        ("focal_length_mm", "focal_length_millimeters"),
                        ("lens_aperture_number", "relative_aperture_number"),
                    ):
                        captured_field_value = getattr(capture_field_patch, capture_field_name)
                        if captured_field_value is not MISSING:
                            setattr(
                                managed_asset_record,
                                asset_attribute_name,
                                captured_field_value,
                            )
                has_persistent_field_changes = database_write_transaction.database_write_session.is_modified(
                    managed_asset_record, include_collections=False
                )
                has_equipment_field_change = bool(
                    changed_field_names.intersection(
                        {
                            "camera_profile_identifier",
                            "primary_optics_id",
                            "filter_profile_identifier",
                            "equipment_setup_id",
                        }
                    )
                )
                if has_equipment_field_change:
                    apply_equipment_change(
                        database_write_transaction.database_write_session,
                        managed_asset_record,
                        asset_patch_payload,
                    )
                current_equipment_tuple = (
                    managed_asset_record.media_asset_camera_id,
                    managed_asset_record.primary_optics_id,
                    managed_asset_record.media_asset_filter_id,
                    managed_asset_record.equipment_setup_id,
                )
                if not has_persistent_field_changes and current_equipment_tuple == previous_equipment_tuple:
                    return _project_asset_detail(
                        database_write_transaction.database_write_session,
                        managed_asset_record,
                    )
                managed_asset_record.asset_row_version += 1
                database_write_transaction.database_write_session.flush()
                detail_projection_result = _project_asset_detail(
                    database_write_transaction.database_write_session,
                    managed_asset_record,
                )
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
                if current_equipment_tuple != previous_equipment_tuple:
                    database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        except BaseException as original_write_error:
            if prepared_rename_transaction is not None:
                try:
                    prepared_rename_transaction.restore_rename_intent(self.database_transaction_manager)
                except Exception as rollback_recovery_error:
                    original_write_error.add_note(f"Asset directory rollback failed ({type(rollback_recovery_error).__name__})")
                    raise WriteUnconfirmedError(
                        public_error_details={
                            "resource_id": target_asset_id,
                            "reason": "asset_directory_rollback_failed",
                        },
                    ) from original_write_error
            raise
        if prepared_rename_transaction is not None:
            prepared_rename_transaction.finish_committed_rename()
        return CommittedWriteReceipt(
            detail_projection_result,
            database_write_transaction.write_receipt_reference,
        )

    def set_frame_excluded(
        self,
        target_asset_id: int,
        target_file_id: int,
        frame_patch_payload: AssetFramePatchInput,
    ) -> FrameExclusionChangeRecord | CommittedWriteReceipt:
        """Change one sequence frame exclusion without rewriting unchanged state.

        Args:
            target_asset_id: Parent sequence identifier.
            target_file_id: Registered file identifier within that sequence.
            frame_patch_payload: Expected parent version and desired exclusion flag.

        Returns:
            Current frame change for a no-op or a committed receipt after a durable change.

        Raises:
            AstroPhotoError: If the parent or file is missing, stale, or not a sequence.
        """
        with self.database_transaction_manager.open_write_transaction() as database_write_transaction:
            managed_asset_record = get_asset_record(database_write_transaction.database_write_session, target_asset_id)
            if managed_asset_record is None:
                raise _create_asset_not_found_error()
            if managed_asset_record.asset_row_version != frame_patch_payload.expected_asset_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if managed_asset_record.asset_media_type != "sequence":
                raise AstroPhotoError(
                    ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "sequence_required"}
                )
            managed_file_record = get_asset_file(
                database_write_transaction.database_write_session,
                target_asset_id,
                target_file_id,
            )
            if managed_file_record is None:
                raise _create_asset_not_found_error()
            has_exclusion_changed = (
                managed_file_record.is_file_excluded != frame_patch_payload.is_frame_excluded
            )
            if has_exclusion_changed:
                database_write_transaction.write_receipt_reference = {"resource_id": target_asset_id}
                managed_file_record.is_file_excluded = frame_patch_payload.is_frame_excluded
                managed_asset_record.asset_row_version += 1
                database_write_transaction.database_write_session.flush()
            frame_change_result = _project_frame_change(
                target_asset_id,
                target_file_id,
                managed_asset_record,
                managed_file_record,
                _calculate_excluded_file_count(
                    database_write_transaction.database_write_session,
                    target_asset_id,
                ),
            )
            if has_exclusion_changed:
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        if not has_exclusion_changed:
            return frame_change_result
        return CommittedWriteReceipt(
            frame_change_result,
            database_write_transaction.write_receipt_reference,
        )
