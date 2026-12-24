"""Imports publish for managed media."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass, field, replace

from pydantic import MISSING
from sqlalchemy.exc import IntegrityError

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.connection.transactions import DatabaseChangeScope
from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.repositories.assets import AssetSourceInput, append_asset_sources, get_asset_file, get_asset_record
from ....database.repositories.media_operations import get_media_operation, update_media_operation, update_media_operation_item
from ....domain.assets import AssetMediaType
from ....domain.equipment import name_key
from ....domain.operations import OperationPhase
from ....schemas.assets import AssetPatch
from ....storage.media import MediaFileIdentity, PublishedAssetDirectoryRecord, StagedAssetDirectoryRecord
from ....storage.media import deletions as media_deletions
from ....storage.media import publication as media_publication
from ...assets.equipment import apply_equipment_change
from ..decoding import MediaFacts
from ..imports.append import _append_unit
from ..imports.models import _Entry, _Plan
from ..imports.sources import _capture_value
from ..operations import _mark_cleanup_pending, _OperationCancelled, _set_item, _update_item, _update_state
from ..runner import OperationControl
from ..runtime import MediaRuntime
from .generated import stage_members
from .prepare import TakeConversion


@dataclass(slots=True)
class _ImageUnit:
    members: list[_Entry]
    stage: StagedAssetDirectoryRecord
    expected_entries: dict[str, MediaFileIdentity] = field(default_factory=dict)
    converted_by_index: dict[int, tuple[MediaFacts, dict[str, object]]] = field(default_factory=dict)
    published: PublishedAssetDirectoryRecord | None = None


def _register_asset(
    session,
    runtime: MediaRuntime,
    operation_id: int,
    plan: _Plan,
    entries: list[_Entry],
    expected_entries: dict[str, MediaFileIdentity],
    converted_by_index: dict[int, tuple[MediaFacts, dict[str, object]]],
) -> dict[str, object]:
    first = entries[0]
    if first.asset_name is None:
        raise ValueError("Import plan has no Asset name")
    provenance: list[AssetSourceInput] = []
    for entry in entries:
        if entry.source_asset_id is None or entry.source_row_version is None or entry.source_file_id is None:
            continue
        source_asset = get_asset_record(session, entry.source_asset_id)
        source_file = get_asset_file(session, entry.source_asset_id, entry.source_file_id)
        if source_asset is None or source_file is None or source_asset.asset_row_version != entry.source_row_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        provenance.append(
            AssetSourceInput(
                source_asset_id=source_asset.media_asset_id,
                source_file_id=source_file.managed_file_id,
                source_summary_payload=entry.source_summary or {},
            )
        )
    asset = MediaAssetRecord(
        asset_media_type=plan.request.media_type,
        media_asset_origin=plan.origin,
        media_asset_name=first.asset_name,
        asset_name_key=name_key(first.asset_name),
        media_asset_notes=plan.request.notes,
        asset_frame_type=plan.request.frame_type,
        media_asset_role=plan.request.role,
        is_asset_calibrated=(
            plan.request.is_calibrated
            if plan.request.is_calibrated is not MISSING
            else True
            if plan.request.role == "master"
            else False
            if plan.request.role == "capture"
            else None
        ),
        media_asset_target=_capture_value(plan.request.capture_fields, "target"),
        captured_at_utc=_capture_value(plan.request.capture_fields, "captured_at"),
        asset_exposure_seconds=_capture_value(plan.request.capture_fields, "exposure_s"),
        media_asset_gain=_capture_value(plan.request.capture_fields, "gain"),
        media_asset_offset=_capture_value(plan.request.capture_fields, "offset"),
        sensor_temperature_celsius=_capture_value(plan.request.capture_fields, "temperature_c"),
        focal_length_mm=_capture_value(plan.request.capture_fields, "focal_length_mm"),
        lens_aperture_number=_capture_value(plan.request.capture_fields, "f_number"),
        media_asset_iso=_capture_value(plan.request.capture_fields, "iso"),
        sensor_binning_factor=_capture_value(plan.request.capture_fields, "bin"),
    )
    session.add(asset)
    session.flush()
    if plan.equipment_basis is not None:
        patch_fields: dict[str, object] = {
            "expected_version": asset.asset_row_version,
            "equipment_basis": plan.equipment_basis,
            "historical": plan.request.historical,
        }
        for field_name in ("camera_id", "primary_optics_id", "equipment_setup_id", "filter_id"):
            value = getattr(plan.request, field_name)
            if value is not MISSING:
                patch_fields[field_name] = value
        apply_equipment_change(session, asset, AssetPatch.model_validate(patch_fields))
    created_result = {
        "asset_id": asset.media_asset_id,
        "media_type": asset.asset_media_type,
        "file_count": len(entries),
        "row_version": asset.asset_row_version,
    }
    for position, entry in enumerate(entries):
        facts, conversion = converted_by_index[entry.item_index]
        filename = entry.stored_filename or entry.name
        identity = expected_entries[filename]
        session.add(
            ManagedFileRecord(
                media_asset_id=asset.media_asset_id,
                managed_file_position=position,
                managed_file_original_filename=entry.name,
                managed_file_stored_filename=filename,
                stored_name_key=filename.casefold(),
                managed_file_format=facts.file_format,
                managed_file_size_bytes=identity.media_size_bytes,
                image_width_pixels=facts.width,
                image_height_pixels=facts.height,
                image_channel_count=facts.channels,
                managed_file_pixel_representation=facts.pixel_representation,
                managed_file_bit_depth=facts.bit_depth,
                managed_file_sample_type=facts.sample_type,
                managed_file_registered_fingerprint=identity.encode_file_identity(),
                managed_file_media_properties=facts.media_properties,
                managed_file_conversion=conversion,
            )
        )
    session.flush()
    append_asset_sources(session, asset.media_asset_id, provenance)
    for position, entry in enumerate(entries):
        filename = entry.stored_filename or entry.name
        relative_key = runtime.files.build_asset_relative_key(plan.request.media_type, first.asset_name, filename)
        update_media_operation_item(
            session,
            operation_id,
            entry.item_index,
            {
                "asset_id": asset.media_asset_id,
                "file_id": None,
                "stage": "committed",
                "error": None,
                "result": {**created_result, "relative_key": relative_key} if position == 0 else {"relative_key": relative_key},
            },
        )
    return created_result


def _publish_unit(
    runtime: MediaRuntime,
    operation_id: int,
    plan: _Plan,
    entries: list[_Entry],
    control: OperationControl,
    take: TakeConversion,
) -> dict[str, object]:
    if not entries:
        raise ValueError("An import unit must contain a file")
    first = entries[0]
    if first.asset_name is None:
        raise ValueError("Import plan has no Asset name")
    if plan.append_target_id is not None:
        return _append_unit(runtime, operation_id, plan, entries, control, take)
    asset_stage_key = runtime.files.allocate_asset_stage_key(operation_id, first.unit_index)
    with runtime.database.open_write_transaction() as tx:
        update_media_operation(tx.database_write_session, operation_id, {"status": "running", "phase": "preparing"})
        _set_item(
            tx.database_write_session,
            operation_id,
            first.item_index,
            stage="preparing",
            intent={"asset_stage_key": asset_stage_key, "asset_name": first.asset_name, "media_type": plan.request.media_type},
        )
    asset_stage = media_publication.create_asset_stage(
        runtime.files,
        operation_id,
        first.unit_index,
        plan.request.media_type,
        first.asset_name,
        requested_stage_key=asset_stage_key,
    )
    directory_identity = {
        "device": asset_stage.stage_directory_identity.storage_device_id,
        "inode": asset_stage.stage_directory_identity.storage_file_number,
    }
    published_asset: PublishedAssetDirectoryRecord | None = None
    converted_by_index: dict[int, tuple[MediaFacts, dict[str, object]]] = {}
    expected_entries: dict[str, MediaFileIdentity] = {}
    try:
        _update_item(runtime, operation_id, first.item_index, stage="preparing", intent={"asset_stage_identity": directory_identity})
        stage_members(
            runtime,
            plan.settings,
            operation_id,
            entries,
            control,
            take,
            asset_stage,
            expected_entries,
            converted_by_index,
        )
        asset_stage = replace(asset_stage, staged_file_entries=tuple(expected_entries.items()))
        if control.stopping:
            raise _OperationCancelled
        published_asset = media_publication.publish_asset_stage(runtime.files, asset_stage, expected_entries)
        with runtime.database.open_write_transaction() as tx:
            operation = get_media_operation(tx.database_write_session, operation_id)
            if operation is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            created_result = _register_asset(
                tx.database_write_session,
                runtime,
                operation_id,
                plan,
                entries,
                expected_entries,
                converted_by_index,
            )
            tx.register_change_scope(DatabaseChangeScope.LIBRARY)
            if plan.equipment_basis is not None:
                tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
            # Item rows and Asset commit together. Materialize the receipt once at termination.
            update_media_operation(
                tx.database_write_session,
                operation_id,
                {"processed": operation.processed_item_count + len(entries), "target_asset_id": created_result["asset_id"]},
            )
            tx.write_receipt_reference = {"resource_id": created_result["asset_id"], "operation_id": operation_id}
        return created_result
    except BaseException as original:
        if not isinstance(original, AstroPhotoError) or original.code != ApplicationErrorCode.WRITE_UNCONFIRMED:
            cleanup_pending = _rollback_asset_directory(
                runtime,
                operation_id,
                first.item_index,
                asset_stage,
                published_asset,
                first.asset_name,
                plan.request.media_type,
                expected_entries,
            )
            if cleanup_pending:
                _mark_cleanup_pending(runtime, operation_id)
        else:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
        raise


class _RegistrationConflict(Exception):
    """Retry only the database step after a known item conflict and full rollback."""


class _BatchRecoveryRequired(RuntimeError):
    """Leave the running operation available to startup recovery."""


def _publish_image_batch(
    runtime: MediaRuntime,
    operation_id: int,
    plan: _Plan,
    unit_members: list[list[_Entry]],
    control: OperationControl,
    take: TakeConversion,
    failures: dict[int, tuple[Exception, OperationPhase]],
    stage_keys: dict[int, str],
) -> int:
    planned: list[tuple[str, _Entry]] = []
    for members in unit_members:
        if len(members) != 1:
            raise ValueError("Image batches require one file per unit")
        first = members[0]
        if first.asset_name is None:
            raise ValueError("Import plan has no Asset name")
        planned.append((stage_keys[first.unit_index], first))
    staging_parent = runtime.files.resolve_library_path("runtime", "staging", "operations", str(operation_id))
    runtime.files.ensure_media_directory(staging_parent)
    units: list[_ImageUnit] = []
    for stage_key, first in planned:
        try:
            stage = media_publication.create_asset_stage(
                runtime.files,
                operation_id,
                first.unit_index,
                plan.request.media_type,
                first.asset_name or "",
                requested_stage_key=stage_key,
                is_parent_ready=True,
            )
        except Exception as exc:
            failures[first.unit_index] = (exc, "preparing")
            continue
        units.append(_ImageUnit([first], stage))
    if not units:
        return 0

    def rollback(items: list[_ImageUnit]) -> None:
        cleanup_pending = False
        for item in items:
            cleanup_pending |= _rollback_asset_directory(
                runtime,
                operation_id,
                item.members[0].item_index,
                item.stage,
                item.published,
                item.stage.media_asset_name,
                plan.request.media_type,
                item.expected_entries,
            )
        if cleanup_pending:
            try:
                _mark_cleanup_pending(runtime, operation_id)
            except Exception as exc:
                raise _BatchRecoveryRequired(f"Cannot persist cleanup for import {operation_id}") from exc

    try:
        with runtime.database.open_write_transaction() as tx:
            update_media_operation(tx.database_write_session, operation_id, {"status": "running", "phase": "preparing"})
            for unit in units:
                first = unit.members[0]
                _set_item(
                    tx.database_write_session,
                    operation_id,
                    first.item_index,
                    stage="preparing",
                    intent={
                        "asset_stage_identity": {
                            "device": unit.stage.stage_directory_identity.storage_device_id,
                            "inode": unit.stage.stage_directory_identity.storage_file_number,
                        }
                    },
                )
    except BaseException as exc:
        if isinstance(exc, AstroPhotoError) and exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
        else:
            rollback(units)
        raise

    pending: list[_ImageUnit] = []
    for position, unit in enumerate(units):
        if control.stopping:
            rollback(pending + units[position:])
            raise _OperationCancelled
        try:
            stage_members(
                runtime,
                plan.settings,
                operation_id,
                unit.members,
                control,
                take,
                unit.stage,
                unit.expected_entries,
                unit.converted_by_index,
                persist_progress=False,
            )
            unit.stage = replace(unit.stage, staged_file_entries=tuple(unit.expected_entries.items()))
        except _OperationCancelled:
            rollback(pending + units[position:])
            raise
        except Exception as exc:
            rollback([unit])
            failures[unit.members[0].unit_index] = (exc, "preparing")
            continue
        except BaseException:
            rollback(pending + units[position:])
            raise
        pending.append(unit)
    if control.stopping:
        rollback(pending)
        raise _OperationCancelled
    if not pending:
        return 0
    try:
        with runtime.database.open_write_transaction() as tx:
            update_media_operation(tx.database_write_session, operation_id, {"status": "running", "phase": "publishing"})
            for unit in pending:
                first = unit.members[0]
                filename = first.stored_filename or first.name
                _set_item(
                    tx.database_write_session,
                    operation_id,
                    first.item_index,
                    stage="publishing",
                    result={"fingerprint": unit.expected_entries[filename].encode_file_identity()},
                )
        publish_parent = runtime.files.resolve_asset_parent(plan.request.media_type)
        runtime.files.ensure_media_directory(publish_parent)
    except BaseException as exc:
        if isinstance(exc, AstroPhotoError) and exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
        else:
            rollback(pending)
        raise
    published_units: list[_ImageUnit] = []
    for position, unit in enumerate(pending):
        if control.stopping:
            rollback(published_units + pending[position:])
            raise _OperationCancelled
        try:
            unit.published = media_publication.publish_asset_stage(
                runtime.files,
                unit.stage,
                unit.expected_entries,
                is_parent_ready=True,
            )
        except Exception as exc:
            rollback([unit])
            failures[unit.members[0].unit_index] = (exc, "publishing")
            continue
        published_units.append(unit)
    if not published_units:
        return 0
    rejected: list[_ImageUnit] = []

    def register(*, isolate: bool) -> None:
        with runtime.database.open_write_transaction() as tx:
            operation = get_media_operation(tx.database_write_session, operation_id)
            if operation is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if operation.is_cancellation_requested or control.stopping:
                raise _OperationCancelled
            processed = operation.processed_item_count
            last_asset_id: object = None
            for unit in published_units:
                try:
                    with tx.database_write_session.begin_nested() if isolate else nullcontext():
                        created_result = _register_asset(
                            tx.database_write_session,
                            runtime,
                            operation_id,
                            plan,
                            unit.members,
                            unit.expected_entries,
                            unit.converted_by_index,
                        )
                except (IntegrityError, AstroPhotoError) as exc:
                    if isinstance(exc, AstroPhotoError) and exc.code not in (
                        ApplicationErrorCode.REVISION_CONFLICT,
                        ApplicationErrorCode.INVALID_REQUEST,
                        ApplicationErrorCode.RESOURCE_NOT_FOUND,
                    ):
                        raise
                    if not isolate:
                        raise _RegistrationConflict from exc
                    rejected.append(unit)
                    failures[unit.members[0].unit_index] = (exc, "publishing")
                    continue
                processed += 1
                last_asset_id = created_result["asset_id"]
            if control.stopping:
                raise _OperationCancelled
            if last_asset_id is not None:
                tx.register_change_scope(DatabaseChangeScope.LIBRARY_IMAGES)
                if plan.equipment_basis is not None:
                    tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)
                update_media_operation(
                    tx.database_write_session,
                    operation_id,
                    {"processed": processed, "target_asset_id": last_asset_id},
                )
                tx.write_receipt_reference = {"resource_id": last_asset_id, "operation_id": operation_id}

    try:
        try:
            register(isolate=False)
        except _RegistrationConflict:
            # A new session sees no state from the failed flush. Never replay file publication.
            register(isolate=True)
    except BaseException as exc:
        if isinstance(exc, AstroPhotoError) and exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
        else:
            rollback(published_units)
        raise
    rollback(rejected)
    return len(published_units) - len(rejected)


def _rollback_asset_directory(
    runtime: MediaRuntime,
    operation_id: int,
    item_index: int,
    stage: StagedAssetDirectoryRecord,
    published: PublishedAssetDirectoryRecord | None,
    asset_name: str,
    media_type: AssetMediaType,
    expected_entries: dict[str, MediaFileIdentity],
) -> bool:
    try:
        if published is not None:
            cleanup_key = runtime.files.allocate_removal_stage_key(operation_id)
            _update_item(runtime, operation_id, item_index, stage="recovering", intent={"cleanup_stage_key": cleanup_key})
            removal = media_deletions.stage_asset_removal(
                runtime.files,
                media_type,
                asset_name,
                operation_id,
                expected_entries,
                requested_stage_key=cleanup_key,
                expected_directory_identity=published.published_directory_identity,
            )
            media_deletions.remove_staged_asset(runtime.files, removal)
        else:
            media_publication.remove_asset_stage(runtime.files, stage, expected_entries)
        return False
    except Exception:
        return True
