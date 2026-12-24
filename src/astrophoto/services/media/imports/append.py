"""Imports append for managed media."""

from __future__ import annotations

from itertools import batched

from sqlalchemy import func, select

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.connection.transactions import DatabaseChangeScope
from ....database.models.assets import ManagedFileRecord
from ....database.repositories.assets import AssetSourceInput, append_asset_sources, get_asset_file, get_asset_record
from ....database.repositories.media_operations import get_media_operation, update_media_operation, update_media_operation_item
from ....storage.media import MediaFileIdentity, PublishedMediaFile, StagedMediaFile
from ....storage.media import publication as media_publication
from ....storage.media import reading as media_reading
from ..decoding import MediaFacts
from ..imports.models import _Entry, _Plan
from ..imports.sources import _library_checks, _verify_library_source
from ..operations import _mark_cleanup_pending, _OperationCancelled, _set_item, _update_state
from ..recovery.imports import discard_append_file
from ..runner import OperationControl
from ..runtime import MediaRuntime
from .prepare import TakeConversion, prepare_file


def _append_unit(
    runtime: MediaRuntime,
    operation_id: int,
    plan: _Plan,
    entries: list[_Entry],
    control: OperationControl,
    take: TakeConversion,
) -> dict[str, object]:
    if plan.append_target_id is None or plan.append_target_version is None or plan.append_before_count is None:
        raise ValueError("Append plan has no target snapshot")
    first = entries[0]
    if first.asset_name is None:
        raise ValueError("Append plan has no target name")
    checkpoint = runtime.settings.import_checkpoint_files
    staged_rows: list[tuple[_Entry, StagedMediaFile, MediaFacts, dict[str, object]]] = []
    published_rows: list[tuple[_Entry, PublishedMediaFile, MediaFacts, dict[str, object]]] = []
    try:
        for batch in batched(entries, checkpoint):
            if control.stopping:
                raise _OperationCancelled
            checks = _library_checks(runtime, batch)
            keys = [runtime.files.allocate_operation_stage_key(operation_id, entry.item_index) for entry in batch]
            with runtime.database.open_write_transaction() as tx:
                if batch[0] is first:
                    update_media_operation(tx.database_write_session, operation_id, {"status": "running", "phase": "preparing"})
                for entry, stage_key in zip(batch, keys, strict=True):
                    _set_item(tx.database_write_session, operation_id, entry.item_index, stage="staging", intent={"stage_key": stage_key})
            for entry, stage_key in zip(batch, keys, strict=True):
                if control.stopping:
                    raise _OperationCancelled
                if entry.source_asset_id is not None:
                    _verify_library_source(runtime, entry, checks)
                staged, facts, conversion = prepare_file(
                    runtime,
                    entry,
                    stage_key,
                    take,
                    control,
                )
                staged_rows.append((entry, staged, facts, conversion))

            # A rename can finish before the next checkpoint. Persist both names and the identity first.
            with runtime.database.open_write_transaction() as tx:
                for entry, staged, _, _ in staged_rows[-len(batch) :]:
                    target = runtime.files.build_asset_relative_key("sequence", first.asset_name, entry.stored_filename or entry.name)
                    _set_item(
                        tx.database_write_session,
                        operation_id,
                        entry.item_index,
                        stage="staged",
                        result={"relative_key": target, "fingerprint": staged.staged_file_fingerprint},
                    )
                if batch[-1] is entries[-1]:
                    update_media_operation(tx.database_write_session, operation_id, {"phase": "publishing"})

        if control.stopping:
            raise _OperationCancelled
        _verify_append_target(runtime, plan)
        for staged_batch in batched(staged_rows, checkpoint):
            for entry, staged, facts, conversion in staged_batch:
                if control.stopping:
                    raise _OperationCancelled
                published = media_publication.publish_staged_file(
                    runtime.files,
                    staged,
                    asset_media_type="sequence",
                    media_asset_name=first.asset_name,
                    stored_media_filename=entry.stored_filename or entry.name,
                )
                published_rows.append((entry, published, facts, conversion))
            with runtime.database.open_write_transaction() as tx:
                for entry, published, _, _ in published_rows[-len(staged_batch) :]:
                    _set_item(
                        tx.database_write_session,
                        operation_id,
                        entry.item_index,
                        stage="published",
                        result={"relative_key": published.published_relative_key},
                    )
                if len(published_rows) == len(entries):
                    update_media_operation(tx.database_write_session, operation_id, {"phase": "committing"})

        _verify_append_directory(runtime, plan, published_rows)
        if control.stopping:
            raise _OperationCancelled
        with runtime.database.open_write_transaction() as tx:
            asset = get_asset_record(tx.database_write_session, plan.append_target_id)
            current_count = (
                tx.database_write_session.scalar(
                    select(func.count()).select_from(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == plan.append_target_id)
                )
                or 0
            )
            if (
                asset is None
                or asset.asset_media_type != "sequence"
                or asset.asset_row_version != plan.append_target_version
                or current_count != plan.append_before_count
            ):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            provenance: list[AssetSourceInput] = []
            for entry, _published, _facts, _conversion in published_rows:
                if entry.source_asset_id is None or entry.source_file_id is None or entry.source_row_version is None:
                    continue
                source_asset = get_asset_record(tx.database_write_session, entry.source_asset_id)
                source_file = get_asset_file(tx.database_write_session, entry.source_asset_id, entry.source_file_id)
                if source_asset is None or source_file is None or source_asset.asset_row_version != entry.source_row_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                provenance.append(
                    AssetSourceInput(
                        source_asset_id=source_asset.media_asset_id,
                        source_file_id=source_file.managed_file_id,
                        source_summary_payload=entry.source_summary or {},
                    )
                )
            asset.asset_row_version += 1
            last_position = tx.database_write_session.scalar(
                select(func.max(ManagedFileRecord.managed_file_position)).where(ManagedFileRecord.media_asset_id == asset.media_asset_id)
            )
            for position, (entry, published, facts, conversion) in enumerate(published_rows, start=last_position + 1):
                tx.database_write_session.add(
                    ManagedFileRecord(
                        media_asset_id=asset.media_asset_id,
                        managed_file_position=position,
                        managed_file_original_filename=entry.name,
                        managed_file_stored_filename=published.stored_media_filename,
                        stored_name_key=published.stored_media_filename.casefold(),
                        managed_file_format=facts.file_format,
                        managed_file_size_bytes=published.published_size_bytes,
                        image_width_pixels=facts.width,
                        image_height_pixels=facts.height,
                        image_channel_count=facts.channels,
                        managed_file_pixel_representation=facts.pixel_representation,
                        managed_file_bit_depth=facts.bit_depth,
                        managed_file_sample_type=facts.sample_type,
                        managed_file_registered_fingerprint=published.published_file_fingerprint,
                        managed_file_media_properties=facts.media_properties,
                        managed_file_conversion=conversion,
                    )
                )
            tx.database_write_session.flush()
            append_asset_sources(tx.database_write_session, asset.media_asset_id, provenance)
            operation = get_media_operation(tx.database_write_session, operation_id)
            if operation is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            receipt = dict(operation.media_operation_receipt or {})
            append_result = {
                "asset_id": asset.media_asset_id,
                "added_count": len(published_rows),
                "file_count": plan.append_before_count + len(published_rows),
                "row_version": asset.asset_row_version,
            }
            receipt.update({"append": True, "append_result": append_result})
            for position, (entry, published, _facts, _conversion) in enumerate(published_rows):
                update_media_operation_item(
                    tx.database_write_session,
                    operation_id,
                    entry.item_index,
                    {
                        "asset_id": asset.media_asset_id,
                        "stage": "committed",
                        "error": None,
                        "result": {**append_result, "relative_key": published.published_relative_key}
                        if position == 0
                        else {"relative_key": published.published_relative_key},
                    },
                )
            update_media_operation(
                tx.database_write_session,
                operation_id,
                {
                    "processed": operation.processed_item_count + len(published_rows),
                    "receipt": receipt,
                    "target_asset_id": asset.media_asset_id,
                },
            )
            tx.write_receipt_reference = {"resource_id": asset.media_asset_id, "operation_id": operation_id}
            tx.register_change_scope(DatabaseChangeScope.LIBRARY)
        return append_result
    except BaseException as original:
        if isinstance(original, AstroPhotoError) and original.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
            raise
        cleanup_pending = False
        for entry, staged, _, _ in reversed(staged_rows):
            try:
                target = runtime.files.build_asset_relative_key("sequence", first.asset_name, entry.stored_filename or entry.name)
                discard_append_file(runtime, operation_id, staged, target)
            except Exception:
                cleanup_pending = True
        if cleanup_pending:
            _mark_cleanup_pending(runtime, operation_id)
        raise


def _verify_append_target(runtime: MediaRuntime, plan: _Plan) -> None:
    if plan.append_target_id is None or plan.append_target_version is None or plan.append_before_count is None:
        raise ValueError("Append target snapshot is incomplete")
    with runtime.database.open_read_session() as session:
        asset = get_asset_record(session, plan.append_target_id)
        count = (
            session.scalar(
                select(func.count()).select_from(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == plan.append_target_id)
            )
            or 0
        )
        if (
            asset is None
            or asset.asset_media_type != "sequence"
            or asset.asset_row_version != plan.append_target_version
            or count != plan.append_before_count
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    actual = dict(media_reading.list_asset_entries(runtime.files, "sequence", plan.entries[0].asset_name or ""))
    if actual != dict(plan.append_manifest):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"})


def _verify_append_directory(
    runtime: MediaRuntime,
    plan: _Plan,
    published: list[tuple[_Entry, PublishedMediaFile, MediaFacts, dict[str, object]]],
) -> None:
    expected = dict(plan.append_manifest)
    expected.update(
        {
            item.stored_media_filename: MediaFileIdentity.decode_file_identity(item.published_file_fingerprint)
            for _entry, item, _facts, _conversion in published
        }
    )
    actual = dict(media_reading.list_asset_entries(runtime.files, "sequence", plan.entries[0].asset_name or ""))
    if actual != expected:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"})
