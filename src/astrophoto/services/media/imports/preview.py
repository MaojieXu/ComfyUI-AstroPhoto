"""Imports preview for managed media."""

from __future__ import annotations

import base64
import shutil
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from pydantic import MISSING
from sqlalchemy import select

from ....core.config.system import RuntimeMediaSettings
from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.repositories.assets import get_asset_file, get_asset_record
from ....database.repositories.media_operations import get_media_operation
from ....domain.assets import AssetOrigin
from ....domain.operations import OperationCallerScope
from ....schemas.assets import EquipmentBasis
from ....schemas.media import (
    ImportDefaults,
    ImportPlan,
    ImportPlanItem,
    ImportPrefillSource,
    LibraryImagesSource,
    MediaImportInput,
    PlanSelectionSource,
    SequenceFrameSource,
    UploadSource,
)
from ....storage.media import reading as media_reading
from ...assets.equipment import capture_equipment_basis
from .. import decoding
from ..decoding.models import blocked
from ..imports.models import _Entry, _Plan, _Source
from ..imports.sources import (
    _FITS_SUFFIX,
    _append_target,
    _asset_names,
    _common_initial_values,
    _is_known_nonmedia,
    _library_checks,
    _library_source,
    _natural_key,
    _occupied_names,
    _prefill_sources,
    _resolve_sources,
    _source_configuration,
    _source_identity_key,
    _verify_library_source,
)
from ..imports.uploads import _expire_plans, _upload_sources, release_uploads
from ..operations import _can_retry_import, _import_units, _retryable_units, _utc
from ..runtime import MediaRuntime


def check_settings(plan: _Plan, current: RuntimeMediaSettings) -> None:
    if plan.settings != current and any(entry.probe.action in ("to_fits", "to_npy") or entry.probe.can_copy_fits for entry in plan.entries):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "import_settings_changed"})


def preview(
    runtime: MediaRuntime,
    data: MediaImportInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
    workflow_sources: list[_Source] | None = None,
) -> ImportPlan:

    settings = runtime.settings
    ignored = 0
    plan_origin: AssetOrigin = "imported"
    plan_initial_values: ImportDefaults | None = None
    plan_prefill_sources: tuple[ImportPrefillSource, ...] = ()
    previous = None
    if workflow_sources is not None:
        sources = workflow_sources
        plan_origin = "workflow"
    elif isinstance(data.source, UploadSource):
        sources = _upload_sources(runtime, data.source, caller_scope)
    elif isinstance(data.source, (LibraryImagesSource, SequenceFrameSource)):
        sources = _library_sources(runtime, data.source)
        plan_origin = "library_copy"
        data = data.model_copy(update={"order": "explicit"})
    elif isinstance(data.source, PlanSelectionSource):
        previous = _get_plan(runtime, data.source.preview_id)
        if previous.caller_scope != caller_scope:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if previous.consumed_operation_id is not None:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
        if data.retry_for is not None and data.retry_for != previous.request.retry_for:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "retry_target_changed"})
        if data.media_type != previous.request.media_type or (
            previous.request.retry_for is None and data.append_to != previous.request.append_to
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "plan_target_changed"})
        source_by_index = {entry.source_index: entry for entry in previous.entries}
        if not set(data.source.indices).issubset(source_by_index):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "plan_selection_out_of_range"})
        selected_entries = tuple(source_by_index[index] for index in data.source.indices)
        if previous.origin == "library_copy":
            checks = _library_checks(runtime, selected_entries)
            for entry in selected_entries:
                _verify_library_source(runtime, entry, checks)
        sources = [
            _Source(
                entry.path,
                entry.name,
                entry.upload_id,
                entry.source_asset_id,
                entry.source_file_id,
                entry.source_row_version,
                entry.source_summary,
                entry.source_index,
                entry.fingerprint,
                entry.probe,
                path_admitted=entry.upload_id is not None,
            )
            for entry in selected_entries
        ]
        data = data.model_copy(update={"order": "explicit", "retry_for": previous.request.retry_for})
        ignored = previous.ignored_count
        plan_origin = previous.origin

    else:
        sources = _resolve_sources(runtime, data.source)
    if len(sources) > runtime.settings.max_plan_items:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "media_plan_limit"})

    if data.retry_for is not None:
        data, equipment_basis, retry_count = _retry_request(runtime, data, caller_scope, plan_origin)
    blockers: list[str] = []
    append_target = _append_target(runtime, data)
    if (
        append_target is not None
        and data.is_calibrated is not MISSING
        and (plan_origin != "library_copy" or data.is_calibrated is not append_target["is_calibrated"])
    ):
        raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "configuration_conflict"})
    if plan_origin == "library_copy":
        summaries = [item.source_summary or {} for item in sources]
        if data.media_type == "sequence":
            configs = {_source_configuration(item) for item in summaries}
            if append_target is not None:
                configs.add(append_target["configuration"])
            states = {item.get("is_calibrated") for item in summaries}
            if append_target is not None:
                states.add(append_target["is_calibrated"])
            known = states - {None}
            if len(configs) != 1 or len(known) > 1:
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "configuration_conflict"})
            if known and None in states:
                required = next(iter(known))
                if append_target is not None and append_target["is_calibrated"] is None:
                    blockers.append("declare_target_calibration")
                elif data.is_calibrated is not required:
                    blockers.append("confirm_calibrated" if required else "confirm_uncalibrated")
        if append_target is None:
            plan_initial_values = _common_initial_values(summaries)
        plan_prefill_sources = _prefill_sources(sources)

    if data.order == "natural":
        sources.sort(key=lambda item: _natural_key(item.name))
    names = _asset_names(data, sources, append_name=append_target["asset_name"] if append_target else None)
    if append_target is None:
        occupied_names = _occupied_names(runtime, data.media_type)
        occupied_names.update(runtime.files.list_asset_directory_names(data.media_type))
    folder_names: dict[int, str] = {}
    file_names: dict[int, set[str]] = {}
    entries: list[_Entry] = []
    plan_items: list[ImportPlanItem] = []
    warnings: list[str] = []
    estimated = 0
    unknown_video_size = False
    source_identities: dict[tuple[object, ...], int] = {}
    if data.retry_for is None:
        try:
            equipment_basis = capture_equipment_basis(runtime.database, data, warnings)
        except AstroPhotoError as exc:
            equipment_basis = None
            blockers.append(exc.code.value.lower())

    for source_offset, (source, asset_name) in enumerate(zip(sources, names, strict=True)):
        source_index = source.source_index if source.source_index is not None else source_offset
        fingerprint, probe = _inspect_source(source, data)
        if previous is None and probe.source_format == "unknown" and _is_known_nonmedia(source.name):
            ignored += 1
            continue
        identity_key = _source_identity_key(source, fingerprint)
        duplicate_of = source_identities.get(identity_key)
        source_identities.setdefault(identity_key, source_index)
        unit_index = 0 if data.media_type == "sequence" else len(entries)
        unique_name = folder_names.get(unit_index)
        if unique_name is None:
            if append_target is not None:
                unique_name = append_target["asset_name"]
            else:
                unique_name = runtime.files.allocate_asset_directory_name(asset_name, occupied_storage_names=occupied_names)
                occupied_names.add(unique_name.casefold())
            folder_names[unit_index] = unique_name
            file_names[unit_index] = {name.casefold() for name in append_target["manifest"]} if append_target is not None else set()
        if runtime.image_demo and probe.supported:
            from ..decoding.matrix import matrix_probe

            probe = matrix_probe(probe, single=data.media_type == "image" and len(sources) == 1)
        item_blockers = list(probe.blockers)
        if previous is not None and source.fingerprint != fingerprint:
            item_blockers.append("source_changed")
        if probe.action == "to_ser":
            unknown_video_size |= probe.estimated_output_bytes is None
            if probe.estimated_decoded_bytes is None or probe.estimated_decoded_bytes > runtime.runner.settings.max_decoded_bytes:
                item_blockers.append("decoded_memory_limit")
        if (probe.action in ("to_fits", "to_npy") or probe.can_copy_fits) and (
            probe.estimated_decoded_bytes is None
            or probe.estimated_decoded_bytes > min(settings.max_decoded_bytes, settings.import_pixel_budget_bytes)
        ):
            item_blockers.append("decoded_memory_limit")
        if duplicate_of is not None and not data.keep_duplicates:
            item_blockers.append("duplicate_requires_selection")
        facts = probe.facts
        if append_target is not None and facts is not None and append_target["structures"] != {(facts.width, facts.height, facts.channels)}:
            item_blockers.append("image_structure_conflict")
        blockers.extend(item_blockers)
        output_bytes = probe.estimated_output_bytes
        if output_bytes is not None:
            estimated += output_bytes
        if probe.can_copy_fits:
            probe = replace(probe, action="copy")
            target_extension = _FITS_SUFFIX
        else:
            target_extension = {"to_fits": _FITS_SUFFIX, "to_ser": ".ser", "to_npy": ".npy"}.get(probe.action)
        try:
            stored_filename = runtime.files.allocate_stored_filename(
                source.path.name if source.source_asset_id is not None else source.name,
                target_file_extension=target_extension,
                occupied_storage_names=file_names[unit_index],
            )
            file_names[unit_index].add(stored_filename.casefold())
        except (OSError, ValueError):
            stored_filename = None
            item_blockers.append("invalid_filename")
            blockers.append("invalid_filename")
        source_item_index = len(entries)
        entries.append(
            _Entry(
                source_index,
                source_item_index,
                unit_index,
                source.path,
                source.name,
                source.upload_id,
                fingerprint,
                probe,
                unique_name,
                stored_filename,
                source.source_asset_id,
                source.source_file_id,
                source.source_row_version,
                source.source_summary,
            )
        )
        plan_items.append(
            ImportPlanItem(
                source_index=source_index,
                unit_index=unit_index,
                name=source.name,
                asset_name=unique_name,
                stored_filename=stored_filename,
                duplicate_of=duplicate_of,
                source_format=probe.source_format,
                action=probe.action,
                internal_format=probe.internal_format,
                estimated_output_bytes=output_bytes,
                warnings=list(probe.warnings),
                blockers=item_blockers,
                pixel_representation=probe.pixel_representation,
                source_bit_depth=probe.source_bit_depth,
                linearity=probe.linearity,
                processing_evidence=[],
            )
        )
        warnings.extend(probe.warnings)

    if (
        data.media_type == "sequence"
        and len({(f.width, f.height, f.channels) for entry in entries if (f := entry.probe.facts) is not None}) > 1
    ):
        blockers.append("image_structure_conflict")
    if data.retry_for is not None:
        if len({entry.unit_index for entry in entries}) != 1:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_unit_count_mismatch"})
        if len(entries) != retry_count:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_file_count_mismatch"})
    if not entries:
        blockers.append("no_importable_media")
    try:
        available = shutil.disk_usage(runtime.files.library_storage_root).free
    except OSError:
        available = None
    if estimated and available is not None and estimated > available:
        blockers.append("insufficient_space")
    preview_id = uuid.uuid4().hex
    now = datetime.now(UTC)
    plan = _Plan(
        settings=settings,
        preview_id=preview_id,
        caller_scope=caller_scope,
        created_at=now,
        request=data,
        entries=tuple(entries),
        ignored_count=ignored,
        plan_items=tuple(plan_items),
        blockers=tuple(dict.fromkeys(blockers)),
        warnings=tuple(dict.fromkeys(warnings)),
        estimated_peak_bytes=estimated if estimated and not unknown_video_size else None,
        available_bytes=available,
        origin=plan_origin,
        equipment_basis=equipment_basis,
        append_target_id=append_target["asset_id"] if append_target else None,
        append_target_version=append_target["row_version"] if append_target else None,
        append_before_count=append_target["before_count"] if append_target else None,
        append_manifest=tuple(sorted(append_target["manifest"].items())) if append_target else (),
        initial_values=plan_initial_values,
        prefill_sources=plan_prefill_sources,
    )
    with runtime._plans_lock:
        _expire_plans(runtime, now)
        if previous is not None and runtime._plans.get(previous.preview_id) is not previous:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
        runtime._plans[preview_id] = plan
        if previous is not None:
            del runtime._plans[previous.preview_id]
            old_uploads = {entry.upload_id for entry in previous.entries if entry.upload_id}
            new_uploads = {entry.upload_id for entry in plan.entries if entry.upload_id}
            release_uploads(runtime, old_uploads - new_uploads)
    return _project_plan(runtime, plan)


def _inspect_source(source: _Source, data: MediaImportInput):
    if source.source_asset_id is not None:
        # The library checkpoint already verified the registered file and version.
        return source.fingerprint, source.probe
    try:
        fingerprint = (
            media_reading.read_authorized_source_identity(source.path)
            if source.path_admitted
            else media_reading.read_source_fingerprint(source.path)
        )
        if source.upload_id and source.fingerprint != fingerprint:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "source_changed"})
        if source.fingerprint == fingerprint and source.probe is not None:
            return fingerprint, source.probe
        return fingerprint, decoding.probe(source.path, data.media_type, original_name=source.name)
    except (OSError, ValueError) as exc:
        if source.upload_id:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND, details={"reason": "upload_expired_or_unavailable"}) from exc
        return None, blocked("unknown", "unreadable")


def _retry_request(runtime: MediaRuntime, data: MediaImportInput, caller_scope: OperationCallerScope, origin: AssetOrigin):
    target = data.retry_for
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, target.operation_id)
        if operation is None or operation.media_operation_caller_scope != caller_scope or operation.media_operation_kind != "import":
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        groups = _import_units(session, operation.media_operation_id, [target.unit_index])
        if not _can_retry_import(operation) or operation.is_cleanup_pending or target.unit_index not in _retryable_units(operation, groups):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "units_not_retryable"})
        count = len(groups[target.unit_index])
        receipt = operation.media_operation_receipt
        saved_origin = (receipt or {}).get("origin")
        allowed_origin = origin == saved_origin or (origin == "imported" and saved_origin == "workflow")
        if not allowed_origin or data.media_type != receipt["request_metadata"]["media_type"]:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "retry_target_changed"})
        metadata = dict(receipt["request_metadata"])
        if metadata.pop("project_target", None) is not None:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "project_target_retired"})
        request = MediaImportInput.model_validate(
            {
                **metadata,
                "source": data.source,
                "retry_for": target,
                "order": data.order,
            }
        )
        if data.append_to is not None and data.append_to != request.append_to:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "retry_target_changed"})
        basis = receipt["equipment_basis"]
        return request, EquipmentBasis.model_validate(basis) if basis else None, count


def read_plan(
    runtime: MediaRuntime,
    preview_id: str,
    *,
    after: str | None = None,
    limit: int = 100,
    caller_scope: OperationCallerScope = "workbench",
) -> ImportPlan:
    plan = _get_plan(runtime, preview_id)
    if plan.caller_scope != caller_scope:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    start = _read_plan_cursor(preview_id, after)
    end = min(start + limit, len(plan.plan_items))
    return _project_plan(runtime, plan, start=start, end=end)


def revoke_plan(runtime: MediaRuntime, preview_id: str, *, caller_scope: OperationCallerScope) -> None:
    with runtime._plans_lock:
        plan = runtime._plans.get(preview_id)
        if plan is None:
            return
        if plan.caller_scope != caller_scope:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if plan.consumed_operation_id is not None:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
        del runtime._plans[preview_id]


def _project_plan(runtime: MediaRuntime, plan: _Plan, *, start: int = 0, end: int | None = None) -> ImportPlan:
    end = min(end if end is not None else len(plan.plan_items), len(plan.plan_items))
    cursor = _plan_cursor(plan.preview_id, end) if end < len(plan.plan_items) else None
    state = "blocked" if plan.blockers else "ready"
    append_to = None
    planned_asset_count = len({entry.unit_index for entry in plan.entries})
    if plan.append_target_id is not None:
        before_count = plan.append_before_count or 0
        append_to = {
            "asset_id": plan.append_target_id,
            "expected_version": plan.append_target_version,
            "before_count": before_count,
            "added_count": len(plan.entries),
            "after_count": before_count + len(plan.entries),
        }
        planned_asset_count = 0
    return ImportPlan(
        preview_id=plan.preview_id,
        state=state,
        media_type=plan.request.media_type,
        ignored_count=plan.ignored_count,
        input_file_count=len(plan.entries) + plan.ignored_count,
        planned_asset_count=planned_asset_count,
        estimated_peak_bytes=plan.estimated_peak_bytes,
        available_bytes=plan.available_bytes,
        allowed=state == "ready",
        blockers=list(plan.blockers),
        warnings=list(plan.warnings),
        expires_at_utc=_utc(plan.created_at + timedelta(seconds=runtime.settings.preview_ttl_seconds)),
        equipment_basis=plan.equipment_basis.model_dump(mode="json", exclude_unset=True) if plan.equipment_basis else None,
        items=list(plan.plan_items[start:end]),
        total=len(plan.plan_items),
        next_cursor=cursor,
        append_to=append_to,
        initial_values=plan.initial_values,
        prefill_sources=list(plan.prefill_sources),
    )


def _get_plan(runtime: MediaRuntime, preview_id: str) -> _Plan:
    with runtime._plans_lock:
        plan = runtime._plans.get(preview_id)
        if plan is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if datetime.now(UTC) - plan.created_at > timedelta(seconds=runtime.settings.preview_ttl_seconds):
            runtime._plans.pop(preview_id, None)
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return plan


def _library_sources(runtime: MediaRuntime, source: LibraryImagesSource | SequenceFrameSource) -> list[_Source]:
    sources: list[_Source] = []
    with runtime.database.open_read_session() as session:
        if isinstance(source, LibraryImagesSource):
            ids = {item.asset_id for item in source.items}
            assets = {
                asset.media_asset_id: asset
                for asset in session.scalars(select(MediaAssetRecord).where(MediaAssetRecord.media_asset_id.in_(ids)))
            }
            files: dict[int, list[ManagedFileRecord]] = {}
            for row in session.scalars(select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id.in_(ids))):
                files.setdefault(row.media_asset_id, []).append(row)
            for input_item in source.items:
                asset = assets.get(input_item.asset_id)
                if asset is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if asset.asset_media_type != "image":
                    raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "image_source_required"})
                if asset.asset_row_version != input_item.expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                rows = files.get(asset.media_asset_id, [])
                if len(rows) != 1:
                    raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "single_image_file_required"})
                media_file = rows[0]
                sources.append(_library_source(runtime.files, asset, media_file))
        else:
            asset = get_asset_record(session, source.asset_id)
            if asset is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if asset.asset_media_type != "sequence":
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "sequence_source_required"})
            if asset.asset_row_version != source.expected_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            media_file = get_asset_file(session, asset.media_asset_id, source.file_id)
            if media_file is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            sources.append(_library_source(runtime.files, asset, media_file))

    return sources


def _plan_cursor(preview_id: str, index: int) -> str:
    payload = f"{preview_id}:{index}".encode("ascii")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _read_plan_cursor(preview_id: str, cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        payload = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode("ascii")
        plan_id, index = payload.split(":", 1)
        if plan_id != preview_id or not index.isdecimal():
            raise ValueError
        return int(index)
    except (ValueError, UnicodeError):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None
