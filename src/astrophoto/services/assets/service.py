"""Database-backed Asset queries and metadata updates."""

from dataclasses import dataclass

from pydantic import MISSING
from sqlalchemy import select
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
from ...domain.assets import master_role_allowed
from ...domain.equipment import name_key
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
from ...storage.media import reading as media_reading
from .equipment import apply_equipment_change
from .projections import _detail, _statistics_values, _summary
from .rename import AssetRename
from .tokens import AssetTokens


def _not_found() -> AstroPhotoError:
    return AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)


def _asset(session: Session, selector: int | str) -> MediaAssetRecord:
    if isinstance(selector, int) and not isinstance(selector, bool):
        item = get_asset_record(session, selector)
        if item is None:
            raise _not_found()
        return item
    key = name_key(selector)
    matches = find_asset_records_by_name(session, key, 4)
    if matches.matched_record_count == 0:
        raise _not_found()
    if matches.matched_record_count != 1:
        raise AstroPhotoError(
            ApplicationErrorCode.INVALID_REQUEST,
            details={
                "reason": "ambiguous_name",
                "candidates": [
                    {"id": item.media_asset_id, "media_type": item.asset_media_type, "name": item.media_asset_name}
                    for item in matches.page_item_records
                ],
            },
        )
    return matches.page_item_records[0]


@dataclass(frozen=True, slots=True)
class AssetService:
    database: DatabaseTransactionManager
    tokens: AssetTokens
    managed_files: ManagedMediaPaths

    def list(self, query: AssetQuery) -> AssetPage:
        after = self.tokens.list_key(query)
        with self.database.open_read_session() as session:
            page = list_asset_items(
                session,
                query,
                asset_sort_field=query.sort,
                asset_sort_direction=query.direction,
                asset_page_key=after,
                maximum_item_count=query.limit,
            )
            summaries = []
            for item in page.page_item_records:
                summary = _summary(
                    item.selected_asset_record,
                    item.registered_file_count,
                    item.excluded_file_count,
                    item.matched_file_record,
                    item.has_matrix_format,
                )
                summaries.append(summary)
            return AssetPage(
                items=summaries,
                total=page.matched_record_count,
                next_cursor=self.tokens.list_cursor(query, page.next_page_cursor),
            )

    def get(self, selector: int | str) -> AssetDetail:
        with self.database.open_read_session() as session:
            return _detail(session, _asset(session, selector))

    def files(self, asset_id: int, query: FileQuery) -> FilePage:
        with self.database.open_read_session() as session:
            asset = get_asset_record(session, asset_id)
            if asset is None:
                raise _not_found()
            if asset.asset_row_version != query.expected_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            after = self.tokens.scoped_key("files", AssetFilters(), query.after, (asset_id, query.expected_version))
            page = list_asset_files(
                session,
                asset,
                after_file_position=after,
                starting_file_position=None if query.start_position is MISSING else query.start_position,
                maximum_item_count=query.limit,
            )
            return FilePage(
                asset_id=asset_id,
                row_version=page.asset_row_version,
                total=page.matched_record_count,
                excluded_count=page.excluded_file_count,
                items=[
                    ManagedFileSummary(
                        file_id=row.managed_file_id,
                        position=row.managed_file_position,
                        name=row.managed_file_original_filename,
                        stored_filename=row.managed_file_stored_filename,
                        file_format=row.managed_file_format,
                        size_bytes=row.managed_file_size_bytes,
                        read_state=media_reading.inspect_file_presence(
                            self.managed_files, asset.asset_media_type, asset.media_asset_name, row.managed_file_stored_filename
                        ),
                        media_properties=FileMediaProperties(
                            width=row.image_width_pixels,
                            height=row.image_height_pixels,
                            channels=row.image_channel_count,
                            pixel_representation=row.managed_file_pixel_representation,
                            bit_depth=row.managed_file_bit_depth,
                            sample_type=row.managed_file_sample_type,
                        ),
                        conversion=ConversionInfo(
                            source_format=row.managed_file_conversion.get("source_format", row.managed_file_format),
                            conversion_method=row.managed_file_conversion.get("conversion_method", "copy"),
                            decoder_name=row.managed_file_conversion.get("decoder_name"),
                            decoder_version=row.managed_file_conversion.get("decoder_version"),
                        ),
                        excluded=row.is_file_excluded if asset.asset_media_type == "sequence" else MISSING,
                    )
                    for row in page.page_item_records
                ],
                next_cursor=self.tokens.scoped_cursor("files", AssetFilters(), page.next_page_cursor, (asset_id, query.expected_version)),
            )

    def references(self, selector: int | str, query: RelationQuery) -> ReferencePage:
        with self.database.open_read_session() as session:
            asset = _asset(session, selector)
            relation = "derived_result" if query.relation is MISSING else query.relation
            after = self.tokens.scoped_key("references", AssetFilters(), query.after, (asset.media_asset_id, relation))
            page = list_asset_references(session, asset.media_asset_id, relation, after_asset_id=after, maximum_item_count=query.limit)
            if page is None:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "relation_not_available"})
            items = [AssetReference(relation=relation, id=row.media_asset_id, name=row.media_asset_name) for row in page.page_item_records]
            return ReferencePage(
                asset_id=asset.media_asset_id,
                row_version=asset.asset_row_version,
                counts={relation: page.matched_record_count},
                items=items,
                total=page.matched_record_count,
                next_cursor=self.tokens.scoped_cursor(
                    "references", AssetFilters(), page.next_page_cursor, (asset.media_asset_id, relation)
                ),
            )

    def provenance(self, selector: int | str, query: SourceQuery) -> SourcePage:
        with self.database.open_read_session() as session:
            asset = _asset(session, selector)
            after = self.tokens.scoped_key("sources", AssetFilters(), query.after, (asset.media_asset_id,))
            page = list_asset_sources(session, asset.media_asset_id, after_source_position=after, maximum_item_count=query.limit)
            source_ids = [source.source_asset_id for source in page.page_item_records]
            sources = (
                {
                    row.media_asset_id: row
                    for row in session.scalars(select(MediaAssetRecord).where(MediaAssetRecord.media_asset_id.in_(source_ids)))
                }
                if source_ids
                else {}
            )
            items = []
            for source in page.page_item_records:
                current = sources.get(source.source_asset_id)
                summary = source.asset_source_summary
                items.append(
                    AssetSourceSummary(
                        position=source.asset_source_position,
                        source_asset_id=source.source_asset_id,
                        name=current.media_asset_name if current is not None else summary["name"],
                        media_type=current.asset_media_type if current is not None else summary["media_type"],
                        row_version=current.asset_row_version if current is not None else summary["row_version"],
                        source_deleted=source.is_source_deleted or current is None,
                        source_file_id=source.source_file_id if source.source_file_id is not None else MISSING,
                        frame_index=source.asset_source_frame_index if source.asset_source_frame_index is not None else MISSING,
                        time_offset_s=source.source_offset_seconds if source.source_offset_seconds is not None else MISSING,
                        workflow_ref=source.asset_source_workflow_ref if source.asset_source_workflow_ref is not None else MISSING,
                        external_reference=source.asset_source_external_reference
                        if source.asset_source_external_reference is not None
                        else MISSING,
                    )
                )
            return SourcePage(
                asset_id=asset.media_asset_id,
                items=items,
                total=page.matched_record_count,
                next_cursor=self.tokens.scoped_cursor("sources", AssetFilters(), page.next_page_cursor, (asset.media_asset_id,)),
            )

    def statistics(self, query: AssetStatisticsQuery) -> AssetStatistics:
        with self.database.open_read_session() as session:
            totals, groups = calculate_asset_statistics(
                session, query, statistics_group_kind=None if query.group_by is MISSING else query.group_by
            )
            ids = [row.filter_record_id for row in groups if row.filter_record_id is not None]
            devices = get_devices_by_ids(session, ids)
            return AssetStatistics(
                totals=AssetStatisticsTotal(**_statistics_values(totals)),
                groups=[
                    FrameRoleStatistics(**_statistics_values(row), frame_type=row.asset_frame_type, role=row.asset_role_kind)
                    if row.asset_role_kind is not None
                    else AssetStatisticsGroup(
                        **_statistics_values(row),
                        filter_id=row.filter_record_id,
                        filter_name=devices[row.filter_record_id].equipment_profile_name if row.filter_record_id in devices else None,
                    )
                    for row in groups
                ],
            )

    def update(self, asset_id: int, data: AssetPatch) -> AssetDetail | CommittedWriteReceipt:
        """Apply a versioned asset edit and coordinate any managed path changes."""
        renamed: AssetRename | None = None
        try:
            with self.database.open_write_transaction() as tx:
                asset = get_asset_record(tx.database_write_session, asset_id)
                if asset is None:
                    raise _not_found()
                if asset.asset_row_version != data.expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                tx.write_receipt_reference = {"resource_id": asset.media_asset_id}
                if data.role is not MISSING and not master_role_allowed(asset.asset_media_type, data.role):
                    raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "master_image_only"})
                previous_equipment = (
                    asset.media_asset_camera_id,
                    asset.primary_optics_id,
                    asset.media_asset_filter_id,
                    asset.equipment_setup_id,
                )
                changed_fields = data.model_fields_set - {"expected_version", "equipment_basis", "historical"}
                if data.name is not MISSING and data.name != asset.media_asset_name:
                    duplicate_id = tx.database_write_session.scalar(
                        select(MediaAssetRecord.media_asset_id)
                        .where(
                            MediaAssetRecord.asset_media_type == asset.asset_media_type,
                            MediaAssetRecord.asset_name_key == name_key(data.name),
                            MediaAssetRecord.media_asset_id != asset.media_asset_id,
                        )
                        .limit(1)
                    )
                    if duplicate_id is not None:
                        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "asset_name_conflict"})
                    renamed = AssetRename.prepare(tx.database_write_session, self.database, self.managed_files, asset, data.name)
                    renamed.move(tx.database_write_session)
                    asset.media_asset_name = data.name
                    asset.asset_name_key = name_key(data.name)
                for field, asset_field_name in [
                    ("notes", "media_asset_notes"),
                    ("frame_type", "asset_frame_type"),
                    ("role", "media_asset_role"),
                    ("is_calibrated", "is_asset_calibrated"),
                ]:
                    value = getattr(data, field)
                    if value is not MISSING:
                        setattr(asset, asset_field_name, value)
                capture = data.capture_fields
                if capture is not MISSING:
                    for asset_field_name, source in (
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
                        value = getattr(capture, source)
                        if value is not MISSING:
                            setattr(asset, asset_field_name, value)
                fields_changed = tx.database_write_session.is_modified(asset, include_collections=False)
                equipment_changed = bool(changed_fields.intersection({"camera_id", "primary_optics_id", "filter_id", "equipment_setup_id"}))
                if equipment_changed:
                    apply_equipment_change(tx.database_write_session, asset, data)
                current_equipment = (
                    asset.media_asset_camera_id,
                    asset.primary_optics_id,
                    asset.media_asset_filter_id,
                    asset.equipment_setup_id,
                )
                if not fields_changed and current_equipment == previous_equipment:
                    return _detail(tx.database_write_session, asset)
                asset.asset_row_version += 1
                tx.database_write_session.flush()
                result = _detail(tx.database_write_session, asset)
                tx.register_change_scope(DatabaseChangeScope.LIBRARY)
                if current_equipment != previous_equipment:
                    tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        except BaseException as original:
            if renamed is not None:
                try:
                    renamed.reconcile(self.database)
                except Exception as recovery:
                    original.add_note(f"Asset directory rollback failed ({type(recovery).__name__})")
                    raise WriteUnconfirmedError(
                        details={"resource_id": asset_id, "reason": "asset_directory_rollback_failed"},
                    ) from original
            raise
        if renamed is not None:
            renamed.committed()
        return CommittedWriteReceipt(result, tx.write_receipt_reference)

    def set_frame_excluded(self, asset_id: int, file_id: int, data: FramePatch) -> FrameChange | CommittedWriteReceipt:
        with self.database.open_write_transaction() as tx:
            asset = get_asset_record(tx.database_write_session, asset_id)
            if asset is None:
                raise _not_found()
            if asset.asset_row_version != data.expected_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if asset.asset_media_type != "sequence":
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "sequence_required"})
            file = get_asset_file(tx.database_write_session, asset_id, file_id)
            if file is None:
                raise _not_found()
            if file.is_file_excluded == data.excluded:
                from sqlalchemy import func, select

                count = (
                    tx.database_write_session.scalar(
                        select(func.count())
                        .select_from(ManagedFileRecord)
                        .where(ManagedFileRecord.media_asset_id == asset_id, ManagedFileRecord.is_file_excluded.is_(True))
                    )
                    or 0
                )
                return FrameChange(
                    asset_id=asset_id,
                    file_id=file_id,
                    row_version=asset.asset_row_version,
                    excluded=file.is_file_excluded,
                    excluded_count=count,
                )
            tx.write_receipt_reference = {"resource_id": asset_id}
            file.is_file_excluded = data.excluded
            asset.asset_row_version += 1
            tx.database_write_session.flush()
            from sqlalchemy import func, select

            count = (
                tx.database_write_session.scalar(
                    select(func.count())
                    .select_from(ManagedFileRecord)
                    .where(ManagedFileRecord.media_asset_id == asset_id, ManagedFileRecord.is_file_excluded.is_(True))
                )
                or 0
            )
            result = FrameChange(
                asset_id=asset_id,
                file_id=file_id,
                row_version=asset.asset_row_version,
                excluded=file.is_file_excluded,
                excluded_count=count,
            )
            tx.register_change_scope(DatabaseChangeScope.LIBRARY)
        return CommittedWriteReceipt(result, tx.write_receipt_reference)
