"""Imports publish for managed media."""

from __future__ import annotations

from pydantic import MISSING

from ....core.error_catalog import ErrorCode
from ....core.errors import AstroPhotoError
from ....database.models.assets import Asset, ManagedFile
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
from ....domain.assets import CALIBRATION_MASTER_FRAME_TYPES, AssetMediaType
from ....domain.equipment import name_key
from ....schemas.assets import AssetPatch
from ....storage.media import AssetDirectoryStage, FileIdentity, PublishedAssetDirectory, StagedFile
from ....storage.media import deletions as media_deletions
from ....storage.media import publication as media_publication
from ....storage.media import staging as media_staging
from ...assets.equipment import apply_equipment_change
from ..imports.append import _append_unit
from ..imports.models import _Entry, _Plan
from ..imports.sources import _capture_value, _verify_library_source
from ..operations import _manifest_json, _mark_cleanup_pending, _OperationCancelled, _update_item, _update_state
from ..runner import OperationControl
from ..runtime import MediaRuntime
from .prepare import prepare_file


def _publish_unit(
    runtime: MediaRuntime, operation_id: int, plan: _Plan, entries: list[_Entry], control: OperationControl
) -> dict[str, object]:
    if not entries:
        raise ValueError("An import unit must contain a file")
    first = entries[0]
    if first.asset_name is None:
        raise ValueError("Import plan has no Asset name")
    if plan.append_target_id is not None:
        return _append_unit(runtime, operation_id, plan, entries, control)
    _update_state(runtime, operation_id, status="running", phase="preparing")
    asset_stage_key = runtime.files.new_asset_stage_key(operation_id, first.unit_index)
    _update_item(
        runtime,
        operation_id,
        first.item_index,
        stage="preparing",
        intent={
            "asset_stage_key": asset_stage_key,
            "asset_name": first.asset_name,
            "media_type": plan.request.media_type,
        },
    )
    asset_stage = media_publication.create_asset_stage(
        runtime.files,
        operation_id,
        first.unit_index,
        plan.request.media_type,
        first.asset_name,
        stage_key=asset_stage_key,
    )
    directory_identity = {
        "device": asset_stage.directory_identity.device,
        "inode": asset_stage.directory_identity.inode,
    }
    _update_item(
        runtime,
        operation_id,
        first.item_index,
        stage="preparing",
        intent={"asset_stage_identity": directory_identity},
    )
    published_asset: PublishedAssetDirectory | None = None
    converted_by_index: dict[int, tuple[object, dict[str, object]]] = {}
    unpublished_stages: list[StagedFile] = []
    try:
        for entry in entries:
            if control.stopping:
                raise _OperationCancelled
            if entry.source_asset_id is not None:
                _verify_library_source(runtime, entry)
            _update_item(
                runtime,
                operation_id,
                entry.item_index,
                stage="copying",
                intent={"asset_stage_key": asset_stage.stage_key, "asset_name": first.asset_name},
            )

            stage_key = runtime.files.new_operation_stage_key(operation_id, entry.item_index)
            _update_item(runtime, operation_id, entry.item_index, stage="staging", intent={"stage_key": stage_key})
            staged, facts, conversion = prepare_file(runtime, entry, stage_key)
            unpublished_stages.append(staged)
            _update_item(
                runtime,
                operation_id,
                entry.item_index,
                stage="staging",
                intent={
                    "asset_stage_key": asset_stage.stage_key,
                    "source_sha256": conversion["source_sha256"],
                    "source_size_bytes": conversion["source_size_bytes"],
                    "asset_stage_identity": directory_identity,
                    "asset_name": first.asset_name,
                    "media_type": plan.request.media_type,
                    "stored_filename": entry.stored_filename or entry.name,
                },
                result={
                    "size_bytes": staged.size_bytes,
                    "sha256": staged.sha256,
                    "fingerprint": staged.fingerprint,
                },
            )
            asset_stage = media_publication.add_staged_file(
                runtime.files,
                asset_stage,
                staged,
                entry.stored_filename or entry.name,
            )
            unpublished_stages.remove(staged)
            converted_by_index[entry.item_index] = (facts, conversion)
            _update_item(
                runtime,
                operation_id,
                entry.item_index,
                stage="staged",
                intent={
                    "asset_stage_key": asset_stage.stage_key,
                    "asset_stage_identity": directory_identity,
                    "asset_name": first.asset_name,
                    "stored_filename": entry.stored_filename or entry.name,
                },
                result={"size_bytes": staged.size_bytes, "sha256": staged.sha256, "fingerprint": staged.fingerprint},
            )
            if control.stopping:
                raise _OperationCancelled
        if control.stopping:
            raise _OperationCancelled
        expected_entries = dict(asset_stage.entries)
        asset_stage = media_publication.verify_asset_stage(runtime.files, asset_stage, expected_entries)
        _update_state(runtime, operation_id, status="running", phase="publishing")
        for entry in entries:
            _update_item(
                runtime,
                operation_id,
                entry.item_index,
                stage="publishing",
                intent={
                    "asset_stage_key": asset_stage.stage_key,
                    "asset_name": first.asset_name,
                    **({"expected_entries": _manifest_json(expected_entries)} if entry.item_index == first.item_index else {}),
                },
            )
        published_asset = media_publication.publish_asset_stage(runtime.files, asset_stage, expected_entries)
        for entry in entries:
            _update_item(
                runtime,
                operation_id,
                entry.item_index,
                stage="published",
                intent={
                    "directory_key": published_asset.relative_key,
                    "asset_name": first.asset_name,
                    **({"expected_entries": _manifest_json(expected_entries)} if entry.item_index == first.item_index else {}),
                },
                result={"directory_key": published_asset.relative_key},
            )
        _update_state(runtime, operation_id, status="running", phase="committing")
        with runtime.database.write() as tx:
            operation = get_operation(tx.session, operation_id)
            if operation is None:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
            provenance: list[AssetSourceInput] = []
            for entry in entries:
                if entry.source_asset_id is None or entry.source_row_version is None or entry.source_file_id is None:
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
            asset = Asset(
                media_type=plan.request.media_type,
                origin=plan.origin,
                name=first.asset_name,
                name_key=name_key(first.asset_name),
                notes=plan.request.notes,
                frame_type=plan.request.frame_type,
                role=plan.request.role,
                is_calibrated=(
                    plan.request.is_calibrated
                    if plan.request.is_calibrated is not MISSING
                    else True
                    if plan.request.role == "master"
                    else False
                    if plan.request.role == "capture"
                    else None
                ),
                target=_capture_value(plan.request.capture_fields, "target"),
                captured_at_utc=_capture_value(plan.request.capture_fields, "captured_at"),
                exposure_s=_capture_value(plan.request.capture_fields, "exposure_s"),
                gain=_capture_value(plan.request.capture_fields, "gain"),
                offset=_capture_value(plan.request.capture_fields, "offset"),
                temperature_c=_capture_value(plan.request.capture_fields, "temperature_c"),
                focal_length_mm=_capture_value(plan.request.capture_fields, "focal_length_mm"),
                f_number=_capture_value(plan.request.capture_fields, "f_number"),
                iso=_capture_value(plan.request.capture_fields, "iso"),
                bin=_capture_value(plan.request.capture_fields, "bin"),
                calibration_enabled=(
                    True if plan.request.role == "master" and plan.request.frame_type in CALIBRATION_MASTER_FRAME_TYPES else None
                ),
            )
            tx.session.add(asset)
            tx.session.flush()
            if plan.equipment_basis is not None:
                patch_fields: dict[str, object] = {
                    "expected_version": asset.row_version,
                    "equipment_basis": plan.equipment_basis,
                    "historical": plan.request.historical,
                }
                for field in ("camera_id", "primary_optics_id", "equipment_setup_id", "filter_id"):
                    value = getattr(plan.request, field)
                    if value is not MISSING:
                        patch_fields[field] = value
                apply_equipment_change(tx.session, asset, AssetPatch.model_validate(patch_fields))
                tx.changed(ChangeScope.EQUIPMENT)
            created_result = {
                "asset_id": asset.id,
                "media_type": asset.media_type,
                "file_count": len(entries),
                "row_version": asset.row_version,
            }
            for position, entry in enumerate(entries):
                facts, conversion = converted_by_index[entry.item_index]
                filename = entry.stored_filename or entry.name
                identity = expected_entries[filename]
                tx.session.add(
                    ManagedFile(
                        asset_id=asset.id,
                        position=position,
                        original_filename=entry.name,
                        stored_filename=filename,
                        stored_name_key=filename.casefold(),
                        file_format=facts.file_format,
                        size_bytes=identity.size_bytes,
                        content_sha256=identity.sha256,
                        width=facts.width,
                        height=facts.height,
                        channels=facts.channels,
                        pixel_representation=facts.pixel_representation,
                        cfa_pattern=facts.cfa_pattern,
                        bit_depth=facts.bit_depth,
                        sample_type=facts.sample_type,
                        registered_fingerprint=identity.as_json(),
                        media_properties=facts.media_properties,
                        conversion=conversion,
                    )
                )
            tx.session.flush()
            append_sources(tx.session, asset.id, provenance)
            operation = get_operation(tx.session, operation_id)
            assert operation is not None
            for position, entry in enumerate(entries):
                filename = entry.stored_filename or entry.name
                relative_key = runtime.files.asset_relative_key(plan.request.media_type, first.asset_name, filename)
                update_operation_item(
                    tx.session,
                    operation_id,
                    entry.item_index,
                    {
                        "asset_id": asset.id,
                        "file_id": None,
                        "stage": "committed",
                        "error": None,
                        "result": {**created_result, "relative_key": relative_key} if position == 0 else {"relative_key": relative_key},
                    },
                )
            receipt = dict(operation.receipt or {})
            created = list(receipt.get("created", []))
            created.append({"unit_index": first.unit_index, **created_result})
            failed = [item for item in receipt.get("failed", []) if item.get("unit_index") != first.unit_index]
            remaining = [item for item in receipt.get("remaining", []) if item != first.unit_index]
            receipt.update(
                {
                    "planned_asset_count": len({item.unit_index for item in plan.entries}),
                    "created": created,
                    "failed": failed,
                    "remaining": remaining,
                }
            )
            update_operation(
                tx.session,
                operation_id,
                {"processed": operation.processed + len(entries), "receipt": receipt, "target_asset_id": asset.id},
            )
            tx.reference = {"resource_id": asset.id, "operation_id": operation_id}
            tx.changed(ChangeScope.LIBRARY)
        return created_result
    except BaseException as original:
        if not isinstance(original, AstroPhotoError) or original.code != ErrorCode.WRITE_UNCONFIRMED:
            cleanup_pending = _rollback_asset_directory(
                runtime,
                operation_id,
                first.item_index,
                asset_stage,
                published_asset,
                first.asset_name,
                plan.request.media_type,
                dict(asset_stage.entries),
            )
            for staged in reversed(unpublished_stages):
                try:
                    media_staging.discard_staged(runtime.files, staged)
                except FileNotFoundError:
                    pass
                except Exception:
                    cleanup_pending = True
            if cleanup_pending:
                _mark_cleanup_pending(runtime, operation_id)
        else:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
        raise


def _rollback_asset_directory(
    runtime: MediaRuntime,
    operation_id: int,
    item_index: int,
    stage: AssetDirectoryStage,
    published: PublishedAssetDirectory | None,
    asset_name: str,
    media_type: AssetMediaType,
    expected_entries: dict[str, FileIdentity],
) -> bool:
    try:
        if published is not None:
            cleanup_key = runtime.files.new_asset_removal_stage_key(operation_id)
            _update_item(runtime, operation_id, item_index, stage="recovering", intent={"cleanup_stage_key": cleanup_key})
            removal = media_deletions.stage_asset_removal(
                runtime.files,
                media_type,
                asset_name,
                operation_id,
                expected_entries,
                staged_key=cleanup_key,
                expected_directory_identity=published.directory_identity,
            )
            media_deletions.purge_asset_removal(runtime.files, removal)
        else:
            media_publication.discard_asset_stage(runtime.files, stage, expected_entries)
        return False
    except Exception:
        return True
