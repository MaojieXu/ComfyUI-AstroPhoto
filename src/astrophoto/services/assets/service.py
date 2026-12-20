"""Database-backed Asset queries and metadata updates."""

from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import MISSING
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError, WriteUnconfirmedError
from ...core.receipts import Committed
from ...database.models.assets import Asset, ManagedFile
from ...database.repositories.assets import (
    asset_statistics,
    find_by_name,
    get_asset,
    get_file,
    list_assets,
    list_files,
    list_references,
    list_sources,
)
from ...database.repositories.equipment.devices import get_devices_by_ids
from ...database.repositories.projects import folder, positions
from ...database.session import ChangeScope, Database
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
from ...storage.media import ManagedMediaFiles
from ...storage.media import reading as media_reading
from .equipment import apply_equipment_change
from .projections import _detail, _statistics_values, _summary
from .rename import AssetRename
from .tokens import AssetTokens


def _not_found() -> AstroPhotoError:
    return AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)


def _asset(session: Session, selector: int | str) -> Asset:
    if isinstance(selector, int) and not isinstance(selector, bool):
        item = get_asset(session, selector)
        if item is None:
            raise _not_found()
        return item
    key = name_key(selector)
    matches = find_by_name(session, key, 4)
    if matches.total == 0:
        raise _not_found()
    if matches.total != 1:
        raise AstroPhotoError(
            ErrorCode.INVALID_REQUEST,
            details={
                "reason": "ambiguous_name",
                "candidates": [{"id": item.id, "media_type": item.media_type, "name": item.name} for item in matches.items],
            },
        )
    return matches.items[0]


@dataclass(frozen=True, slots=True)
class AssetService:
    database: Database
    tokens: AssetTokens
    managed_files: ManagedMediaFiles

    def list(self, query: AssetQuery) -> AssetPage:
        after = self.tokens.list_key(query)
        with self.database.read() as session:
            if query.project_id is not MISSING and query.project_folder_id is not MISSING:
                folder(session, query.project_id, query.project_folder_id)
            page = list_assets(session, query, sort=query.sort, direction=query.direction, after=after, limit=query.limit)
            summaries = []
            for item in page.items:
                summary = _summary(item.asset, item.file_count, item.excluded_count, item.match)
                summaries.append(summary)
            return AssetPage(
                items=summaries,
                total=page.total,
                next_cursor=self.tokens.list_cursor(query, page.next_key),
            )

    def get(self, selector: int | str) -> AssetDetail:
        with self.database.read() as session:
            return _detail(session, _asset(session, selector))

    def files(self, asset_id: int, query: FileQuery) -> FilePage:
        with self.database.read() as session:
            asset = get_asset(session, asset_id)
            if asset is None:
                raise _not_found()
            if asset.row_version != query.expected_version:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            after = self.tokens.scoped_key("files", AssetFilters(), query.after, (asset_id, query.expected_version))
            page = list_files(
                session,
                asset,
                after=after,
                start_position=None if query.start_position is MISSING else query.start_position,
                limit=query.limit,
            )
            return FilePage(
                asset_id=asset_id,
                row_version=page.row_version,
                total=page.total,
                excluded_count=page.excluded_count,
                items=[
                    ManagedFileSummary(
                        file_id=row.id,
                        position=row.position,
                        name=row.original_filename,
                        stored_filename=row.stored_filename,
                        file_format=row.file_format,
                        size_bytes=row.size_bytes,
                        read_state=media_reading.presence(self.managed_files, asset.media_type, asset.name, row.stored_filename),
                        media_properties=FileMediaProperties(
                            width=row.width,
                            height=row.height,
                            channels=row.channels,
                            pixel_representation=row.pixel_representation,
                            bit_depth=row.bit_depth,
                            sample_type=row.sample_type,
                        ),
                        conversion=ConversionInfo(
                            source_format=row.conversion.get("source_format", row.file_format),
                            conversion_method=row.conversion.get("conversion_method", "copy"),
                            decoder_name=row.conversion.get("decoder_name"),
                            decoder_version=row.conversion.get("decoder_version"),
                        ),
                        excluded=row.excluded if asset.media_type == "sequence" else MISSING,
                    )
                    for row in page.items
                ],
                next_cursor=self.tokens.scoped_cursor("files", AssetFilters(), page.next_key, (asset_id, query.expected_version)),
            )

    def references(self, selector: int | str, query: RelationQuery) -> ReferencePage:
        with self.database.read() as session:
            asset = _asset(session, selector)
            relation = "derived_result" if query.relation is MISSING else query.relation
            after = self.tokens.scoped_key("references", AssetFilters(), query.after, (asset.id, relation))
            if relation == "project":
                refs, total = positions(session, asset.id, query.limit + 1, after)
                key = refs[query.limit - 1].reference_id if len(refs) > query.limit else None
                return ReferencePage(
                    asset_id=asset.id,
                    row_version=asset.row_version,
                    counts={relation: total},
                    items=refs[: query.limit],
                    total=total,
                    next_cursor=self.tokens.scoped_cursor("references", AssetFilters(), key, (asset.id, relation)),
                )
            page = list_references(session, asset.id, relation, after=after, limit=query.limit)
            if page is None:
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "relation_not_available"})
            items = [AssetReference(relation=relation, id=row.id, name=row.name) for row in page.items]
            return ReferencePage(
                asset_id=asset.id,
                row_version=asset.row_version,
                counts={relation: page.total},
                items=items,
                total=page.total,
                next_cursor=self.tokens.scoped_cursor("references", AssetFilters(), page.next_key, (asset.id, relation)),
            )

    def provenance(self, selector: int | str, query: SourceQuery) -> SourcePage:
        with self.database.read() as session:
            asset = _asset(session, selector)
            after = self.tokens.scoped_key("sources", AssetFilters(), query.after, (asset.id,))
            page = list_sources(session, asset.id, after=after, limit=query.limit)
            source_ids = [source.source_asset_id for source in page.items]
            sources = {row.id: row for row in session.scalars(select(Asset).where(Asset.id.in_(source_ids)))} if source_ids else {}
            items = []
            for source in page.items:
                current = sources.get(source.source_asset_id)
                summary = source.source_summary
                items.append(
                    AssetSourceSummary(
                        position=source.position,
                        source_asset_id=source.source_asset_id,
                        name=current.name if current is not None else summary["name"],
                        media_type=current.media_type if current is not None else summary["media_type"],
                        row_version=current.row_version if current is not None else summary["row_version"],
                        source_deleted=source.source_deleted or current is None,
                        source_file_id=source.source_file_id if source.source_file_id is not None else MISSING,
                        frame_index=source.frame_index if source.frame_index is not None else MISSING,
                        time_offset_s=source.time_offset_s if source.time_offset_s is not None else MISSING,
                        workflow_ref=source.workflow_ref if source.workflow_ref is not None else MISSING,
                        external_reference=source.external_reference if source.external_reference is not None else MISSING,
                    )
                )
            return SourcePage(
                asset_id=asset.id,
                items=items,
                total=page.total,
                next_cursor=self.tokens.scoped_cursor("sources", AssetFilters(), page.next_key, (asset.id,)),
            )

    def statistics(self, query: AssetStatisticsQuery) -> AssetStatistics:
        with self.database.read() as session:
            if query.project_id is not MISSING and query.project_folder_id is not MISSING:
                folder(session, query.project_id, query.project_folder_id)
            totals, groups = asset_statistics(session, query, group_by=None if query.group_by is MISSING else query.group_by)
            ids = [row.filter_id for row in groups if row.filter_id is not None]
            devices = get_devices_by_ids(session, ids)
            return AssetStatistics(
                totals=AssetStatisticsTotal(**_statistics_values(totals)),
                groups=[
                    FrameRoleStatistics(**_statistics_values(row), frame_type=row.frame_type, role=row.role)
                    if row.role is not None
                    else AssetStatisticsGroup(
                        **_statistics_values(row),
                        filter_id=row.filter_id,
                        filter_name=devices[row.filter_id].name if row.filter_id in devices else None,
                    )
                    for row in groups
                ],
            )

    def update(self, asset_id: int, data: AssetPatch) -> AssetDetail | Committed:
        renamed: AssetRename | None = None
        try:
            with self.database.write() as tx:
                asset = get_asset(tx.session, asset_id)
                if asset is None:
                    raise _not_found()
                if asset.row_version != data.expected_version:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
                tx.reference = {"resource_id": asset.id}
                if data.role == "master" and asset.media_type != "image":
                    raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "master_image_only"})
                previous_equipment = (asset.camera_id, asset.primary_optics_id, asset.filter_id, asset.equipment_setup_id)
                changed_fields = data.model_fields_set - {"expected_version", "equipment_basis", "historical"}
                if data.name is not MISSING and data.name != asset.name:
                    duplicate_id = tx.session.scalar(
                        select(Asset.id)
                        .where(
                            Asset.media_type == asset.media_type,
                            Asset.name_key == name_key(data.name),
                            Asset.id != asset.id,
                        )
                        .limit(1)
                    )
                    if duplicate_id is not None:
                        raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "asset_name_conflict"})
                    renamed = AssetRename.prepare(tx.session, self.database, self.managed_files, asset, data.name)
                    renamed.move(tx.session)
                    asset.name = data.name
                    asset.name_key = name_key(data.name)
                for field in ("notes", "frame_type", "role", "is_calibrated"):
                    value = getattr(data, field)
                    if value is not MISSING:
                        setattr(asset, field, value)
                capture = data.capture_fields
                if capture is not MISSING:
                    for target, source in (
                        ("target", "target"),
                        ("captured_at_utc", "captured_at"),
                        ("exposure_s", "exposure_s"),
                        ("gain", "gain"),
                        ("offset", "offset"),
                        ("iso", "iso"),
                        ("temperature_c", "temperature_c"),
                        ("bin", "bin"),
                        ("focal_length_mm", "focal_length_mm"),
                        ("f_number", "f_number"),
                    ):
                        value = getattr(capture, source)
                        if value is not MISSING:
                            if source == "captured_at" and value is not None:
                                value = (
                                    datetime.fromisoformat(value.replace("Z", "+00:00"))
                                    .astimezone(UTC)
                                    .isoformat(timespec="microseconds")
                                    .replace("+00:00", "Z")
                                )
                            setattr(asset, target, value)
                fields_changed = tx.session.is_modified(asset, include_collections=False)
                equipment_changed = bool(changed_fields.intersection({"camera_id", "primary_optics_id", "filter_id", "equipment_setup_id"}))
                if equipment_changed:
                    apply_equipment_change(tx.session, asset, data)
                current_equipment = (asset.camera_id, asset.primary_optics_id, asset.filter_id, asset.equipment_setup_id)
                if not fields_changed and current_equipment == previous_equipment:
                    return _detail(tx.session, asset)
                asset.row_version += 1
                tx.session.flush()
                result = _detail(tx.session, asset)
                tx.changed(ChangeScope.LIBRARY)
                if current_equipment != previous_equipment:
                    tx.changed(ChangeScope.EQUIPMENT)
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
        return Committed(result, tx.reference)

    def set_frame_excluded(self, asset_id: int, file_id: int, data: FramePatch) -> FrameChange | Committed:
        with self.database.write() as tx:
            asset = get_asset(tx.session, asset_id)
            if asset is None:
                raise _not_found()
            if asset.row_version != data.expected_version:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            if asset.media_type != "sequence":
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "sequence_required"})
            file = get_file(tx.session, asset_id, file_id)
            if file is None:
                raise _not_found()
            if file.excluded == data.excluded:
                from sqlalchemy import func, select

                count = (
                    tx.session.scalar(
                        select(func.count())
                        .select_from(ManagedFile)
                        .where(ManagedFile.asset_id == asset_id, ManagedFile.excluded.is_(True))
                    )
                    or 0
                )
                return FrameChange(
                    asset_id=asset_id, file_id=file_id, row_version=asset.row_version, excluded=file.excluded, excluded_count=count
                )
            tx.reference = {"resource_id": asset_id}
            file.excluded = data.excluded
            asset.row_version += 1
            tx.session.flush()
            from sqlalchemy import func, select

            count = (
                tx.session.scalar(
                    select(func.count()).select_from(ManagedFile).where(ManagedFile.asset_id == asset_id, ManagedFile.excluded.is_(True))
                )
                or 0
            )
            result = FrameChange(
                asset_id=asset_id, file_id=file_id, row_version=asset.row_version, excluded=file.excluded, excluded_count=count
            )
            tx.changed(ChangeScope.LIBRARY)
        return Committed(result, tx.reference)
