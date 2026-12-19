"""Imports append for managed media."""

from __future__ import annotations

from sqlalchemy import func, select

from ....core.error_catalog import ErrorCode
from ....core.errors import AstroPhotoError
from ....database.models.assets import ManagedFile
from ....database.repositories.assets import (
    AssetSourceInput,
    append_sources,
    get_asset,
    get_file,
    get_operation,
    update_operation,
    update_operation_item,
)
from ....database.session import ChangeScope
from ....storage.media import FileIdentity, StagedFile
from ....storage.media import deletions as media_deletions
from ....storage.media import publication as media_publication
from ....storage.media import reading as media_reading
from ....storage.media import staging as media_staging
from ..imports.models import _Entry, _Plan
from ..imports.sources import _verify_library_source
from ..operations import _mark_cleanup_pending, _OperationCancelled, _update_item, _update_state
from ..runner import OperationControl
from ..runtime import MediaRuntime
from .prepare import prepare_file


def _append_unit(
    runtime: MediaRuntime,
    operation_id: int,
    plan: _Plan,
    entries: list[_Entry],
    control: OperationControl,
) -> dict[str, object]:
    if plan.append_target_id is None or plan.append_target_version is None or plan.append_before_count is None:
        raise ValueError("Append plan has no target snapshot")
    first = entries[0]
    if first.asset_name is None:
        raise ValueError("Append plan has no target name")
    _verify_append_target(runtime, plan)
    _update_state(runtime, operation_id, status="running", phase="preparing")
    staged_rows: list[tuple[_Entry, StagedFile, object, dict[str, object]]] = []
    unpublished: list[StagedFile] = []
    published_rows: list[tuple[_Entry, object, object, dict[str, object]]] = []
    try:
        for entry in entries:
            if control.stopping:
                raise _OperationCancelled
            if entry.source_asset_id is not None:
                _verify_library_source(runtime, entry)
            _update_item(runtime, operation_id, entry.item_index, stage="copying")

            stage_key = runtime.files.new_operation_stage_key(operation_id, entry.item_index)
            _update_item(runtime, operation_id, entry.item_index, stage="staging", intent={"stage_key": stage_key})
            staged, facts, conversion = prepare_file(runtime, entry, stage_key)
            unpublished.append(staged)
            staged_rows.append((entry, staged, facts, conversion))
            _update_item(
                runtime,
                operation_id,
                entry.item_index,
                stage="staged",
                intent={
                    "stage_key": staged.relative_key,
                    "stored_filename": entry.stored_filename,
                    "source_sha256": conversion["source_sha256"],
                    "source_size_bytes": conversion["source_size_bytes"],
                },
                result={
                    "size_bytes": staged.size_bytes,
                    "sha256": staged.sha256,
                    "fingerprint": staged.fingerprint,
                },
            )

        if control.stopping:
            raise _OperationCancelled
        _verify_append_target(runtime, plan)
        _update_state(runtime, operation_id, status="running", phase="publishing")
        for entry, staged, facts, conversion in staged_rows:
            published = media_publication.publish(
                runtime.files,
                staged,
                media_type="sequence",
                asset_name=first.asset_name,
                stored_filename=entry.stored_filename or entry.name,
            )
            unpublished.remove(staged)
            published_rows.append((entry, published, facts, conversion))
            _update_item(
                runtime,
                operation_id,
                entry.item_index,
                stage="published",
                result={"relative_key": published.relative_key, "fingerprint": published.fingerprint},
            )

        _verify_append_directory(runtime, plan, published_rows)
        if control.stopping:
            raise _OperationCancelled
        _update_state(runtime, operation_id, status="running", phase="committing")
        with runtime.database.write() as tx:
            asset = get_asset(tx.session, plan.append_target_id)
            current_count = (
                tx.session.scalar(select(func.count()).select_from(ManagedFile).where(ManagedFile.asset_id == plan.append_target_id)) or 0
            )
            if (
                asset is None
                or asset.media_type != "sequence"
                or asset.row_version != plan.append_target_version
                or current_count != plan.append_before_count
            ):
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            provenance: list[AssetSourceInput] = []
            for entry, _published, _facts, _conversion in published_rows:
                if entry.source_asset_id is None or entry.source_file_id is None or entry.source_row_version is None:
                    continue
                source_asset = get_asset(tx.session, entry.source_asset_id)
                source_file = get_file(tx.session, entry.source_asset_id, entry.source_file_id)
                if source_asset is None or source_file is None or source_asset.row_version != entry.source_row_version:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
                provenance.append(
                    AssetSourceInput(
                        source_asset_id=source_asset.id,
                        source_file_id=source_file.id,
                        source_summary=entry.source_summary or {},
                    )
                )
            asset.row_version += 1
            last_position = tx.session.scalar(select(func.max(ManagedFile.position)).where(ManagedFile.asset_id == asset.id))
            for position, (entry, published, facts, conversion) in enumerate(published_rows, start=last_position + 1):
                tx.session.add(
                    ManagedFile(
                        asset_id=asset.id,
                        position=position,
                        original_filename=entry.name,
                        stored_filename=published.stored_filename,
                        stored_name_key=published.stored_filename.casefold(),
                        file_format=facts.file_format,
                        size_bytes=published.size_bytes,
                        content_sha256=published.sha256,
                        width=facts.width,
                        height=facts.height,
                        channels=facts.channels,
                        pixel_representation=facts.pixel_representation,
                        cfa_pattern=facts.cfa_pattern,
                        bit_depth=facts.bit_depth,
                        sample_type=facts.sample_type,
                        registered_fingerprint=published.fingerprint,
                        media_properties=facts.media_properties,
                        conversion=conversion,
                    )
                )
            tx.session.flush()
            append_sources(tx.session, asset.id, provenance)
            operation = get_operation(tx.session, operation_id)
            if operation is None:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
            receipt = dict(operation.receipt or {})
            append_result = {
                "asset_id": asset.id,
                "added_count": len(published_rows),
                "file_count": plan.append_before_count + len(published_rows),
                "row_version": asset.row_version,
            }
            receipt.update({"append": True, "append_result": append_result})
            for position, (entry, published, _facts, _conversion) in enumerate(published_rows):
                update_operation_item(
                    tx.session,
                    operation_id,
                    entry.item_index,
                    {
                        "asset_id": asset.id,
                        "stage": "committed",
                        "error": None,
                        "result": {**append_result, "relative_key": published.relative_key}
                        if position == 0
                        else {"relative_key": published.relative_key},
                    },
                )
            update_operation(
                tx.session,
                operation_id,
                {"processed": operation.processed + len(published_rows), "receipt": receipt, "target_asset_id": asset.id},
            )
            tx.reference = {"resource_id": asset.id, "operation_id": operation_id}
            tx.changed(ChangeScope.LIBRARY)
        return append_result
    except BaseException as original:
        if isinstance(original, AstroPhotoError) and original.code == ErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
            raise
        cleanup_pending = False
        for entry, published, _facts, _conversion in reversed(published_rows):
            try:
                identity = FileIdentity(**published.fingerprint)
                cleanup_key = runtime.files.new_operation_stage_key(operation_id, entry.item_index)
                _update_item(
                    runtime,
                    operation_id,
                    entry.item_index,
                    stage="recovering",
                    intent={"cleanup_stage_key": cleanup_key},
                )
                staged = media_deletions.stage_delete(
                    runtime.files,
                    published.relative_key,
                    operation_id,
                    identity,
                    staged_key=cleanup_key,
                )
                media_deletions.purge_delete(runtime.files, staged)
            except Exception:
                cleanup_pending = True
        for staged in reversed(unpublished):
            try:
                media_staging.discard_staged(runtime.files, staged)
            except FileNotFoundError:
                pass
            except Exception:
                cleanup_pending = True
        if cleanup_pending:
            _mark_cleanup_pending(runtime, operation_id)
        raise


def _verify_append_target(runtime: MediaRuntime, plan: _Plan) -> None:
    if plan.append_target_id is None or plan.append_target_version is None or plan.append_before_count is None:
        raise ValueError("Append target snapshot is incomplete")
    with runtime.database.read() as session:
        asset = get_asset(session, plan.append_target_id)
        count = session.scalar(select(func.count()).select_from(ManagedFile).where(ManagedFile.asset_id == plan.append_target_id)) or 0
        if (
            asset is None
            or asset.media_type != "sequence"
            or asset.row_version != plan.append_target_version
            or count != plan.append_before_count
        ):
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
    actual = dict(media_reading.list_asset_entries(runtime.files, "sequence", plan.entries[0].asset_name or ""))
    if actual != dict(plan.append_manifest):
        raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"})


def _verify_append_directory(
    runtime: MediaRuntime,
    plan: _Plan,
    published: list[tuple[_Entry, object, object, dict[str, object]]],
) -> None:
    expected = dict(plan.append_manifest)
    expected.update({item.stored_filename: FileIdentity(**item.fingerprint) for _entry, item, _facts, _conversion in published})
    actual = dict(media_reading.list_asset_entries(runtime.files, "sequence", plan.entries[0].asset_name or ""))
    if actual != expected:
        raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"})
