"""Imports preview for managed media."""

from __future__ import annotations

import base64
import shutil
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import MISSING
from sqlalchemy import select

from ....core.error_catalog import ErrorCode
from ....core.errors import AstroPhotoError
from ....database.models.assets import ManagedFile
from ....database.repositories.assets import get_asset, get_file
from ....domain.assets import AssetOrigin
from ....domain.operations import OperationCallerScope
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
from ..decoding.formats import extension_warnings
from ..imports.models import _Entry, _Plan, _Source
from ..imports.sources import (
    _FITS_SUFFIX,
    _append_target,
    _asset_names,
    _common_initial_values,
    _compatible_file_structure,
    _is_known_nonmedia,
    _library_source,
    _natural_key,
    _occupied_names,
    _prefill_sources,
    _resolve_sources,
    _source_configuration,
    _source_identity_key,
)
from ..imports.uploads import _expire_plans, _release_unused_uploads, _validate_upload_sources
from ..operations import _utc
from ..runtime import MediaRuntime


def preview(
    runtime: MediaRuntime,
    data: MediaImportInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
) -> ImportPlan:

    if isinstance(data.source, UploadSource):
        _validate_upload_sources(runtime, data.source, caller_scope)
    plan_origin: AssetOrigin = "imported"
    plan_initial_values: ImportDefaults | None = None
    plan_prefill_sources: tuple[ImportPrefillSource, ...] = ()
    replaced_preview_id: str | None = None
    if isinstance(data.source, (LibraryImagesSource, SequenceFrameSource)):
        sources = _library_sources(runtime, data)
        plan_origin = "library_copy"
        ignored = 0
        data = data.model_copy(update={"order": "explicit"})
    elif isinstance(data.source, PlanSelectionSource):
        previous = _get_plan(runtime, data.source.preview_id)
        if previous.caller_scope != caller_scope:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if previous.consumed_operation_id is not None:
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
        selected = set(data.source.indices)
        source_by_index = {entry.source_index: entry for entry in previous.entries}
        if not selected.issubset(source_by_index):
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "plan_selection_out_of_range"})
        selected_entries = [source_by_index[index] for index in data.source.indices]
        replaced_preview_id = previous.preview_id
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
            )
            for entry in selected_entries
        ]
        if data.media_type != previous.request.media_type or data.append_to != previous.request.append_to:
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "plan_target_changed"})
        data = data.model_copy(update={"order": "explicit"})
        ignored = previous.ignored_count
        plan_origin = previous.origin

    else:
        sources, ignored = _resolve_sources(runtime, data.source)
    if len(sources) > runtime.settings.max_plan_items:
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "media_plan_limit"})

    blockers: list[str] = []
    append_target = _append_target(runtime, data)
    if (
        append_target is not None
        and data.is_calibrated is not MISSING
        and (plan_origin != "library_copy" or data.is_calibrated is not append_target["is_calibrated"])
    ):
        raise AstroPhotoError(ErrorCode.EQUIPMENT_CONFLICT, details={"reason": "configuration_conflict"})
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
                raise AstroPhotoError(ErrorCode.EQUIPMENT_CONFLICT, details={"reason": "configuration_conflict"})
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
    names = _asset_names(runtime, data, sources, append_name=append_target["asset_name"] if append_target else None)
    occupied_names = _occupied_names(runtime, data.media_type)
    folder_names: dict[int, str] = {}
    file_names: dict[int, set[str]] = {}
    entries: list[_Entry] = []
    plan_items: list[ImportPlanItem] = []
    warnings: list[str] = []
    estimated = 0
    source_identities: dict[tuple[object, ...], int] = {}
    try:
        equipment_basis = capture_equipment_basis(runtime.database, data, warnings)
    except AstroPhotoError as exc:
        equipment_basis = None
        blockers.append(exc.code.value.lower())

    for source_offset, (source, asset_name) in enumerate(zip(sources, names, strict=True)):
        source_index = source.source_index if source.source_index is not None else source_offset
        try:
            fingerprint = media_reading.source_fingerprint(source.path)
            probe = decoding.probe(source.path, data.media_type, max_probe_units=runtime.settings.max_probe_units)
            if source.upload_id and probe.supported:
                warnings_for_name = tuple(code for code in probe.warnings if code != "extension_content_mismatch")
                probe = replace(probe, warnings=(*warnings_for_name, *extension_warnings(Path(source.name), probe.source_format)))
        except (OSError, ValueError, TypeError):
            fingerprint = None
            probe = decoding.ProbeResult(
                "blocked",
                Path(source.name).suffix.lstrip(".").casefold() or "unknown",
                None,
                None,
                None,
                None,
                {},
                None,
                (),
                ("unreadable",),
                None,
            )
        is_nonmedia = _is_known_nonmedia(source.name, probe.source_format)
        if is_nonmedia:
            ignored += 1
            continue
        identity_key = _source_identity_key(source, fingerprint)
        duplicate_of = source_identities.get(identity_key)
        source_identities.setdefault(identity_key, source_index)
        unit_index = 0 if data.media_type == "sequence" or append_target is not None else len(entries)
        unique_name = folder_names.get(unit_index)
        if unique_name is None:
            if append_target is not None:
                unique_name = append_target["asset_name"]
            else:
                unique_name = runtime.files.directory_name(data.media_type, asset_name, occupied=occupied_names)
                occupied_names.add(unique_name)
            folder_names[unit_index] = unique_name
            file_names[unit_index] = set()
        item_blockers = list(probe.blockers)
        if probe.action == "to_fits" and (
            probe.estimated_decoded_bytes is None or probe.estimated_decoded_bytes > runtime.settings.max_decoded_bytes
        ):
            item_blockers.append("decoded_memory_limit")
        if duplicate_of is not None and not data.keep_duplicates:
            item_blockers.append("duplicate_requires_selection")
        if fingerprint is None and not item_blockers:
            item_blockers.append("unreadable")
        if data.media_type == "image" and data.name is not None and len(sources) > 1 and data.names is None:
            item_blockers.append("multiple_image_names_required")
        if data.media_type == "sequence" and probe.media_properties.get("frame_type"):
            item_blockers.append("per_frame_metadata_not_supported")
        if (
            append_target is not None
            and probe.facts is not None
            and not _compatible_file_structure(
                probe.facts,
                append_target["files"],
            )
        ):
            item_blockers.append("image_structure_conflict")
        blockers.extend(item_blockers)
        output_bytes = probe.estimated_output_bytes
        if output_bytes is not None:
            # Raster conversion first writes a verified FITS temp and then copies
            # that output into operation staging before directory publication.
            estimated += output_bytes * (2 if probe.action == "to_fits" else 1)
        target_extension = _FITS_SUFFIX if probe.action == "to_fits" else None
        directory = runtime.files.asset_directory(data.media_type, unique_name)
        try:
            stored_filename = runtime.files.stored_filename(
                directory,
                source.name,
                target_extension=target_extension,
                occupied=file_names[unit_index],
            )
            file_names[unit_index].add(stored_filename)
        except (OSError, ValueError):
            stored_filename = None
            item_blockers.append("invalid_filename")
            blockers.append("invalid_filename")
        source_item_index = len(entries)
        plan_unit_index = 0 if data.media_type == "sequence" else source_item_index
        entries.append(
            _Entry(
                source_index,
                source_item_index,
                plan_unit_index,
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
                unit_index=plan_unit_index,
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
        and len(
            {
                (f.width, f.height, f.channels, f.pixel_representation, f.cfa_pattern)
                for entry in entries
                if (f := entry.probe.facts) is not None
            }
        )
        > 1
    ):
        blockers.append("image_structure_conflict")
    if not entries:
        blockers.append("no_importable_media")
    try:
        available = shutil.disk_usage(runtime.files.layout.root).free
    except OSError:
        available = None
    if estimated and available is not None and estimated > available:
        blockers.append("insufficient_space")
    preview_id = uuid.uuid4().hex
    now = datetime.now(UTC)
    plan = _Plan(
        preview_id=preview_id,
        caller_scope=caller_scope,
        created_at=now,
        request=data,
        entries=tuple(entries),
        ignored_count=ignored,
        plan_items=tuple(plan_items),
        blockers=tuple(dict.fromkeys(blockers)),
        warnings=tuple(dict.fromkeys(warnings)),
        estimated_peak_bytes=estimated if estimated else None,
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
        if replaced_preview_id is not None and (
            runtime._plans.get(replaced_preview_id) is not previous or previous.consumed_operation_id is not None
        ):
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
        runtime._plans[preview_id] = plan
        if replaced_preview_id is not None:
            old = runtime._plans.pop(replaced_preview_id, None)
            if old is not None:
                old_uploads = {entry.upload_id for entry in old.entries if entry.upload_id}
                new_uploads = {entry.upload_id for entry in plan.entries if entry.upload_id}
                _release_unused_uploads(runtime, old_uploads - new_uploads)
    return _project_plan(runtime, plan)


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
        raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
    start = _read_plan_cursor(preview_id, after)
    end = min(start + limit, len(plan.plan_items))
    return _project_plan(runtime, plan, start=start, end=end)


def revoke_plan(runtime: MediaRuntime, preview_id: str, *, caller_scope: OperationCallerScope) -> None:
    with runtime._plans_lock:
        plan = runtime._plans.get(preview_id)
        if plan is None:
            return
        if plan.caller_scope != caller_scope:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if plan.consumed_operation_id is not None:
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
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
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if datetime.now(UTC) - plan.created_at > timedelta(seconds=runtime.settings.preview_ttl_seconds):
            runtime._plans.pop(preview_id, None)
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        return plan


def _library_sources(runtime: MediaRuntime, data: MediaImportInput) -> list[_Source]:
    source = data.source
    sources: list[_Source] = []
    with runtime.database.read() as session:
        if isinstance(source, LibraryImagesSource):
            for input_item in source.items:
                asset = get_asset(session, input_item.asset_id)
                if asset is None:
                    raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
                if asset.media_type != "image":
                    raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "image_source_required"})
                if asset.row_version != input_item.expected_version:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
                rows = list(
                    session.scalars(
                        select(ManagedFile).where(ManagedFile.asset_id == asset.id).order_by(ManagedFile.position, ManagedFile.id)
                    )
                )
                if len(rows) != 1:
                    raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "single_image_file_required"})
                media_file = rows[0]
                sources.append(_library_source(runtime.files, asset, media_file))
        elif isinstance(source, SequenceFrameSource):
            asset = get_asset(session, source.asset_id)
            if asset is None:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
            if asset.media_type != "sequence":
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "sequence_source_required"})
            if asset.row_version != source.expected_version:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            media_file = get_file(session, asset.id, source.file_id)
            if media_file is None:
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
            sources.append(_library_source(runtime.files, asset, media_file))
        else:
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "library_source_required"})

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
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None
