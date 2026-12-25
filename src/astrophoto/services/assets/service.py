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
    AssetDetail,
    AssetFilters,
    AssetPage,
    AssetPatch,
    AssetQuery,
    AssetReference,
    AssetSourceSummary,
    AssetStatistics,
    AssetStatisticsGroup,
    AssetStatisticsQuery,
    AssetStatisticsTotal,
    ConversionInfo,
    FileMediaProperties,
    FilePage,
    FileQuery,
    FrameChange,
    FramePatch,
    FrameRoleStatistics,
    ManagedFileSummary,
    ReferencePage,
    RelationQuery,
    SourcePage,
    SourceQuery,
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
            details={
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
) -> FrameChange:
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
    return FrameChange(
        asset_id=target_asset_id,
        file_id=target_file_id,
        row_version=managed_asset_record.asset_row_version,
        excluded=managed_file_record.is_file_excluded,
        excluded_count=excluded_file_count,
    )


@dataclass(frozen=True, slots=True)
class AssetLibraryService:
    """Read and update library assets through versioned database transactions."""

    database_transaction_manager: DatabaseTransactionManager
    asset_token_manager: AssetTokenManager
    managed_media_paths: ManagedMediaPaths

    def list_asset_summaries(self, asset_page_query: AssetQuery) -> AssetPage:
        """Read one keyset-paginated page of asset summaries.

        Args:
            asset_page_query: Validated filters, ordering, page size, and continuation.

        Returns:
            Matching asset summaries with total count and next continuation.
        """
        page_start_key = self.asset_token_manager.decode_list_cursor(asset_page_query, asset_page_query.after)
        with self.database_transaction_manager.open_read_session() as database_read_session:
            asset_record_page = list_asset_items(
                database_read_session,
                asset_page_query,
                asset_sort_field=asset_page_query.sort,
                asset_sort_direction=asset_page_query.direction,
                asset_page_key=page_start_key,
                maximum_item_count=asset_page_query.limit,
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
            return AssetPage(
                items=projected_asset_summaries,
                total=asset_record_page.matched_record_count,
                next_cursor=self.asset_token_manager.encode_list_cursor(asset_page_query, asset_record_page.next_page_cursor),
            )

    def read_asset_detail(self, target_asset_selector: int | str) -> AssetDetail:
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

    def read_asset_file_page(self, target_asset_id: int, file_page_query: FileQuery) -> FilePage:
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
            if managed_asset_record.asset_row_version != file_page_query.expected_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            decoded_start_position = self.asset_token_manager.decode_scoped_cursor(
                "files",
                AssetFilters(),
                file_page_query.after,
                (target_asset_id, file_page_query.expected_version),
            )
            file_record_page = list_asset_files(
                database_read_session,
                managed_asset_record,
                after_file_position=decoded_start_position,
                starting_file_position=(None if file_page_query.start_position is MISSING else file_page_query.start_position),
                maximum_item_count=file_page_query.limit,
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
                    ManagedFileSummary(
                        file_id=managed_file_record.managed_file_id,
                        position=managed_file_record.managed_file_position,
                        name=managed_file_record.managed_file_original_filename,
                        stored_filename=managed_file_record.managed_file_stored_filename,
                        file_format=managed_file_record.managed_file_format,
                        size_bytes=managed_file_record.managed_file_size_bytes,
                        read_state=registered_read_state,
                        media_properties=FileMediaProperties(
                            width=managed_file_record.image_width_pixels,
                            height=managed_file_record.image_height_pixels,
                            channels=managed_file_record.image_channel_count,
                            pixel_representation=managed_file_record.managed_file_pixel_representation,
                            bit_depth=managed_file_record.managed_file_bit_depth,
                            sample_type=managed_file_record.managed_file_sample_type,
                        ),
                        conversion=ConversionInfo(
                            source_format=managed_file_record.managed_file_conversion.get(
                                "source_format", managed_file_record.managed_file_format
                            ),
                            conversion_method=managed_file_record.managed_file_conversion.get("conversion_method", "copy"),
                            decoder_name=managed_file_record.managed_file_conversion.get("decoder_name"),
                            decoder_version=managed_file_record.managed_file_conversion.get("decoder_version"),
                        ),
                        excluded=(managed_file_record.is_file_excluded if managed_asset_record.asset_media_type == "sequence" else MISSING),
                    )
                )
            return FilePage(
                asset_id=target_asset_id,
                row_version=file_record_page.asset_row_version,
                total=file_record_page.matched_record_count,
                excluded_count=file_record_page.excluded_file_count,
                items=managed_file_summaries,
                next_cursor=self.asset_token_manager.encode_scoped_cursor(
                    "files",
                    AssetFilters(),
                    file_record_page.next_page_cursor,
                    (target_asset_id, file_page_query.expected_version),
                ),
            )

    def read_asset_reference_page(self, target_asset_selector: int | str, relation_page_query: RelationQuery) -> ReferencePage:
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
            selected_relation_kind = "derived_result" if relation_page_query.relation is MISSING else relation_page_query.relation
            decoded_start_identifier = self.asset_token_manager.decode_scoped_cursor(
                "references",
                AssetFilters(),
                relation_page_query.after,
                (managed_asset_record.media_asset_id, selected_relation_kind),
            )
            reference_record_page = list_asset_references(
                database_read_session,
                managed_asset_record.media_asset_id,
                selected_relation_kind,
                after_asset_id=decoded_start_identifier,
                maximum_item_count=relation_page_query.limit,
            )
            if reference_record_page is None:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "relation_not_available"})
            projected_reference_items = [
                AssetReference(
                    relation=selected_relation_kind,
                    id=related_asset_record.media_asset_id,
                    name=related_asset_record.media_asset_name,
                )
                for related_asset_record in reference_record_page.page_item_records
            ]
            return ReferencePage(
                asset_id=managed_asset_record.media_asset_id,
                row_version=managed_asset_record.asset_row_version,
                counts={selected_relation_kind: reference_record_page.matched_record_count},
                items=projected_reference_items,
                total=reference_record_page.matched_record_count,
                next_cursor=self.asset_token_manager.encode_scoped_cursor(
                    "references",
                    AssetFilters(),
                    reference_record_page.next_page_cursor,
                    (managed_asset_record.media_asset_id, selected_relation_kind),
                ),
            )

    def read_asset_provenance(self, target_asset_selector: int | str, source_page_query: SourceQuery) -> SourcePage:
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
                AssetFilters(),
                source_page_query.after,
                (managed_asset_record.media_asset_id,),
            )
            source_record_page = list_asset_sources(
                database_read_session,
                managed_asset_record.media_asset_id,
                after_source_position=decoded_start_position,
                maximum_item_count=source_page_query.limit,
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
                    AssetSourceSummary(
                        position=asset_source_record.asset_source_position,
                        source_asset_id=asset_source_record.source_asset_id,
                        name=(current_source_asset.media_asset_name if current_source_asset is not None else stored_source_summary["name"]),
                        media_type=(
                            current_source_asset.asset_media_type
                            if current_source_asset is not None
                            else stored_source_summary["media_type"]
                        ),
                        row_version=(
                            current_source_asset.asset_row_version
                            if current_source_asset is not None
                            else stored_source_summary["row_version"]
                        ),
                        source_deleted=(asset_source_record.is_source_deleted or current_source_asset is None),
                        source_file_id=(asset_source_record.source_file_id if asset_source_record.source_file_id is not None else MISSING),
                        frame_index=(
                            asset_source_record.asset_source_frame_index
                            if asset_source_record.asset_source_frame_index is not None
                            else MISSING
                        ),
                        time_offset_s=(
                            asset_source_record.source_offset_seconds if asset_source_record.source_offset_seconds is not None else MISSING
                        ),
                        workflow_ref=(
                            asset_source_record.asset_source_workflow_ref
                            if asset_source_record.asset_source_workflow_ref is not None
                            else MISSING
                        ),
                        external_reference=asset_source_record.asset_source_external_reference
                        if asset_source_record.asset_source_external_reference is not None
                        else MISSING,
                    )
                )
            return SourcePage(
                asset_id=managed_asset_record.media_asset_id,
                items=projected_provenance_items,
                total=source_record_page.matched_record_count,
                next_cursor=self.asset_token_manager.encode_scoped_cursor(
                    "sources",
                    AssetFilters(),
                    source_record_page.next_page_cursor,
                    (managed_asset_record.media_asset_id,),
                ),
            )

    def report_asset_statistics(self, asset_statistics_query: AssetStatisticsQuery) -> AssetStatistics:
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
                statistics_group_kind=(None if asset_statistics_query.group_by is MISSING else asset_statistics_query.group_by),
            )
            filter_device_identifiers = [
                statistics_group_row.filter_record_id
                for statistics_group_row in statistics_group_rows
                if statistics_group_row.filter_record_id is not None
            ]
            filter_devices_by_identifier = get_devices_by_ids(database_read_session, filter_device_identifiers)
            return AssetStatistics(
                totals=AssetStatisticsTotal(**_project_statistics_values(calculated_statistics_totals)),
                groups=[
                    FrameRoleStatistics(
                        **_project_statistics_values(statistics_group_row),
                        frame_type=statistics_group_row.asset_frame_type,
                        role=statistics_group_row.asset_role_kind,
                    )
                    if statistics_group_row.asset_role_kind is not None
                    else AssetStatisticsGroup(
                        **_project_statistics_values(statistics_group_row),
                        filter_id=statistics_group_row.filter_record_id,
                        filter_name=(
                            filter_devices_by_identifier[statistics_group_row.filter_record_id].equipment_profile_name
                            if statistics_group_row.filter_record_id in filter_devices_by_identifier
                            else None
                        ),
                    )
                    for statistics_group_row in statistics_group_rows
                ],
            )

    def update_asset_details(self, target_asset_id: int, asset_patch_payload: AssetPatch) -> AssetDetail | CommittedWriteReceipt:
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
                if managed_asset_record.asset_row_version != asset_patch_payload.expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                database_write_transaction.write_receipt_reference = {"resource_id": managed_asset_record.media_asset_id}
                if asset_patch_payload.role is not MISSING and not is_master_role_allowed(
                    managed_asset_record.asset_media_type,
                    asset_patch_payload.role,
                ):
                    raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "master_image_only"})
                previous_equipment_tuple = (
                    managed_asset_record.media_asset_camera_id,
                    managed_asset_record.primary_optics_id,
                    managed_asset_record.media_asset_filter_id,
                    managed_asset_record.equipment_setup_id,
                )
                changed_field_names = asset_patch_payload.model_fields_set - {
                    "expected_version",
                    "equipment_basis",
                    "historical",
                }
                if asset_patch_payload.name is not MISSING and asset_patch_payload.name != managed_asset_record.media_asset_name:
                    conflicting_asset_identifier = database_write_transaction.database_write_session.scalar(
                        select(MediaAssetRecord.media_asset_id)
                        .where(
                            MediaAssetRecord.asset_media_type == managed_asset_record.asset_media_type,
                            MediaAssetRecord.asset_name_key == normalize_search_name_key(asset_patch_payload.name),
                            MediaAssetRecord.media_asset_id != managed_asset_record.media_asset_id,
                        )
                        .limit(1)
                    )
                    if conflicting_asset_identifier is not None:
                        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "asset_name_conflict"})
                    prepared_rename_transaction = AssetRenameTransaction.prepare_rename_intent(
                        database_write_transaction.database_write_session,
                        self.database_transaction_manager,
                        self.managed_media_paths,
                        managed_asset_record,
                        asset_patch_payload.name,
                    )
                    prepared_rename_transaction.move_asset_directory(database_write_transaction.database_write_session)
                    managed_asset_record.media_asset_name = asset_patch_payload.name
                    managed_asset_record.asset_name_key = normalize_search_name_key(asset_patch_payload.name)
                for patch_field_name, asset_attribute_name in [
                    ("notes", "media_asset_notes"),
                    ("frame_type", "asset_frame_type"),
                    ("role", "media_asset_role"),
                    ("is_calibrated", "is_asset_calibrated"),
                ]:
                    pending_field_value = getattr(asset_patch_payload, patch_field_name)
                    if pending_field_value is not MISSING:
                        setattr(
                            managed_asset_record,
                            asset_attribute_name,
                            pending_field_value,
                        )
                capture_field_patch = asset_patch_payload.capture_fields
                if capture_field_patch is not MISSING:
                    for asset_attribute_name, capture_field_name in (
                        ("media_asset_target", "target"),
                        ("captured_at_utc", "captured_at"),
                        ("asset_exposure_seconds", "exposure_s"),
                        ("media_asset_gain", "gain"),
                        ("media_asset_offset", "offset"),
                        ("media_asset_iso", "iso"),
                        ("sensor_temperature_celsius", "temperature_c"),
                        ("sensor_binning_factor", "bin"),
                        ("focal_length_mm", "focal_length_mm"),
                        ("lens_aperture_number", "f_number"),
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
                            "camera_id",
                            "primary_optics_id",
                            "filter_id",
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
                        details={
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
        frame_patch_payload: FramePatch,
    ) -> FrameChange | CommittedWriteReceipt:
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
            if managed_asset_record.asset_row_version != frame_patch_payload.expected_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if managed_asset_record.asset_media_type != "sequence":
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "sequence_required"})
            managed_file_record = get_asset_file(
                database_write_transaction.database_write_session,
                target_asset_id,
                target_file_id,
            )
            if managed_file_record is None:
                raise _create_asset_not_found_error()
            has_exclusion_changed = managed_file_record.is_file_excluded != frame_patch_payload.excluded
            if has_exclusion_changed:
                database_write_transaction.write_receipt_reference = {"resource_id": target_asset_id}
                managed_file_record.is_file_excluded = frame_patch_payload.excluded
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
