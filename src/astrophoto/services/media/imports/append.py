"""Imports append for managed media."""

from __future__ import annotations

from itertools import batched

from sqlalchemy import func, select

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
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
from ....storage.media import FileIdentity, PublishedFile, StagedFile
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
    staged_rows: list[tuple[_Entry, StagedFile, MediaFacts, dict[str, object]]] = []
    published_rows: list[tuple[_Entry, PublishedFile, MediaFacts, dict[str, object]]] = []
    try:
        for batch in batched(entries, checkpoint):
            if control.stopping:
                raise _OperationCancelled
            checks = _library_checks(runtime, batch)
            keys = [runtime.files.new_operation_stage_key(operation_id, entry.item_index) for entry in batch]
            with runtime.database.write() as tx:
                if batch[0] is first:
                    update_operation(tx.session, operation_id, {"status": "running", "phase": "preparing"})
                for entry, stage_key in zip(batch, keys, strict=True):
                    _set_item(tx.session, operation_id, entry.item_index, stage="staging", intent={"stage_key": stage_key})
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
            with runtime.database.write() as tx:
                for entry, staged, _, _ in staged_rows[-len(batch) :]:
                    target = runtime.files.asset_relative_key("sequence", first.asset_name, entry.stored_filename or entry.name)
                    _set_item(
                        tx.session,
                        operation_id,
                        entry.item_index,
                        stage="staged",
                        result={"relative_key": target, "fingerprint": staged.fingerprint},
                    )
                if batch[-1] is entries[-1]:
                    update_operation(tx.session, operation_id, {"phase": "publishing"})

        if control.stopping:
            raise _OperationCancelled
        _verify_append_target(runtime, plan)
        for staged_batch in batched(staged_rows, checkpoint):
            for entry, staged, facts, conversion in staged_batch:
                if control.stopping:
                    raise _OperationCancelled
                published = media_publication.publish(
                    runtime.files,
                    staged,
                    media_type="sequence",
                    asset_name=first.asset_name,
                    stored_filename=entry.stored_filename or entry.name,
                )
                published_rows.append((entry, published, facts, conversion))
            with runtime.database.write() as tx:
                for entry, published, _, _ in published_rows[-len(staged_batch) :]:
                    _set_item(
                        tx.session, operation_id, entry.item_index, stage="published", result={"relative_key": published.relative_key}
                    )
                if len(published_rows) == len(entries):
                    update_operation(tx.session, operation_id, {"phase": "committing"})

        _verify_append_directory(runtime, plan, published_rows)
        if control.stopping:
            raise _OperationCancelled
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
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            provenance: list[AssetSourceInput] = []
            for entry, _published, _facts, _conversion in published_rows:
                if entry.source_asset_id is None or entry.source_file_id is None or entry.source_row_version is None:
                    continue
                source_asset = get_asset(tx.session, entry.source_asset_id)
                source_file = get_file(tx.session, entry.source_asset_id, entry.source_file_id)
                if source_asset is None or source_file is None or source_asset.row_version != entry.source_row_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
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
                        width=facts.width,
                        height=facts.height,
                        channels=facts.channels,
                        pixel_representation=facts.pixel_representation,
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
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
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
        if isinstance(original, AstroPhotoError) and original.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
            raise
        cleanup_pending = False
        for entry, staged, _, _ in reversed(staged_rows):
            try:
                target = runtime.files.asset_relative_key("sequence", first.asset_name, entry.stored_filename or entry.name)
                discard_append_file(runtime, operation_id, staged, target)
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
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    actual = dict(media_reading.list_asset_entries(runtime.files, "sequence", plan.entries[0].asset_name or ""))
    if actual != dict(plan.append_manifest):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"})


def _verify_append_directory(
    runtime: MediaRuntime,
    plan: _Plan,
    published: list[tuple[_Entry, PublishedFile, MediaFacts, dict[str, object]]],
) -> None:
    expected = dict(plan.append_manifest)
    expected.update({item.stored_filename: FileIdentity(**item.fingerprint) for _entry, item, _facts, _conversion in published})
    actual = dict(media_reading.list_asset_entries(runtime.files, "sequence", plan.entries[0].asset_name or ""))
    if actual != expected:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "managed_files_changed"})
