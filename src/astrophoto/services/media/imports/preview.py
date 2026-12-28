"""Resolve proposed media sources and keep caller-owned import previews for selection and commit."""

from __future__ import annotations

import base64
import uuid
from dataclasses import replace
from datetime import UTC, datetime

from pydantic import MISSING
from sqlalchemy import select

from ....core.config.system import RuntimeMediaSettings
from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.repositories.assets import get_asset_file
from ....domain.assets import AssetOriginKind
from ....domain.operations import OperationCallerScope
from ....schemas.assets import EquipmentAssociationBasisInput
from ....schemas.media import (
    AssetImportPlanRecord,
    HostDirectorySource,
    HostPathsSource,
    ImportLocationTarget,
    ImportPlanItem,
    ImportPrefillSnapshot,
    ImportPrefillSource,
    LibraryImagesSource,
    MediaImportInput,
    PlanSelectionSource,
    SequenceFrameSource,
    UploadedFileSource,
)
from ....storage.matrices import ZARR_IMAGE_SUFFIX
from ....storage.media import MediaFileIdentity
from ....storage.media import reading as media_reading_service
from ...assets.equipment import capture_equipment_basis
from ...assets.service import load_required_asset
from .. import decoding
from ..decoding.formats import get_media_suffixes
from ..decoding.models import create_blocked_probe
from ..operations import _check_import_retry_units, _format_utc_timestamp, _group_import_units, _load_owned_import_operation
from ..runtime import MediaLibraryService
from .locations import plan_storage_locations
from .models import _ImportEntrySnapshot, _ImportPlanSnapshot, _ImportSourceSnapshot
from .sources import (
    _allocate_asset_names,
    _build_library_source,
    _build_natural_key,
    _build_shared_import_defaults,
    _build_source_identity_key,
    _collect_prefill_sources,
    _is_known_nonmedia,
    _load_append_target,
    _load_library_checks,
    _load_occupied_asset_names,
    _read_source_configuration,
    _resolve_import_sources,
    _verify_library_source,
)
from .uploads import _build_upload_sources, _remove_expired_import_plans, release_unclaimed_uploads

_DEFAULT_PREVIEW_ITEM_COUNT = 100


def _is_image_budget_required(media_probe_result: decoding.MediaProbeResult) -> bool:
    """Only freshly decoded sources need a pixel budget."""
    return media_probe_result.import_media_action == "to_zarr"


def check_import_plan_settings(import_plan_snapshot: _ImportPlanSnapshot, current_media_settings: RuntimeMediaSettings) -> None:
    """Reject plan reuse when changed media limits would alter its conversion result.

    Args:
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        current_media_settings: Media settings currently active for the runtime.
    """
    if import_plan_snapshot.runtime_media_settings != current_media_settings and any(
        _is_image_budget_required(import_entry_snapshot.media_probe_result)
        for import_entry_snapshot in import_plan_snapshot.import_entry_snapshots
    ):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "import_settings_changed"})


def build_import_preview(
    media_runtime_service: MediaLibraryService,
    media_import_request: MediaImportInput,
    *,
    operation_caller_scope: OperationCallerScope = "workbench",
    workflow_import_sources: list[_ImportSourceSnapshot] | None = None,
    should_defer_probe: bool = False,
    base_import_preview_id: str | None = None,
    should_start_new_sequence: bool = False,
) -> AssetImportPlanRecord:
    """Build a bounded, ownership-checked import plan and register its preview.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_import_request: Validated import request supplied by the caller.
        operation_caller_scope: Caller scope that owns the preview or operation.
        workflow_import_sources: Optional pre-resolved workflow source snapshots.
        should_defer_probe: Inspect native selections in the worker after confirmation.
        base_import_preview_id: Live workbench selection to extend with newly picked files.
        should_start_new_sequence: Put newly selected sources in a separate sequence.
    """
    media_runtime_settings = media_runtime_service.media_runtime_settings
    ignored_file_count = 0
    asset_import_origin: AssetOriginKind = "imported"
    shared_import_defaults: ImportPrefillSnapshot | None = None
    plan_prefill_sources: tuple[ImportPrefillSource, ...] = ()
    previous_import_plan = None
    is_native_selection = (
        should_defer_probe
        and operation_caller_scope == "workbench"
        and isinstance(media_import_request.import_source_spec, (HostPathsSource, HostDirectorySource))
        and media_import_request.import_retry_target is None
        and workflow_import_sources is None
    )
    if should_start_new_sequence and (
        not base_import_preview_id or not is_native_selection
        or media_import_request.imported_media_type != "sequence" or media_import_request.append_target_sequence is not None
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    if base_import_preview_id is not None and not is_native_selection:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    if workflow_import_sources is not None:
        import_source_snapshots = workflow_import_sources
        asset_import_origin = "workflow"
    elif isinstance(media_import_request.import_source_spec, UploadedFileSource):
        import_source_snapshots = _build_upload_sources(
            media_runtime_service, media_import_request.import_source_spec, operation_caller_scope
        )
    elif isinstance(media_import_request.import_source_spec, (LibraryImagesSource, SequenceFrameSource)):
        import_source_snapshots = _build_library_sources(media_runtime_service, media_import_request.import_source_spec)
        asset_import_origin = "library_copy"
        media_import_request = media_import_request.model_copy(update={"source_order_mode": "explicit"})
    elif isinstance(media_import_request.import_source_spec, PlanSelectionSource) or base_import_preview_id is not None:
        previous_preview_id = (
            base_import_preview_id
            if base_import_preview_id is not None
            else media_import_request.import_source_spec.import_preview_identifier
        )
        previous_import_plan = _load_owned_import_plan(media_runtime_service, previous_preview_id, operation_caller_scope)
        if (
            previous_import_plan.consumed_operation_id is not None
            or previous_import_plan.import_preview_id in media_runtime_service.pending_import_submissions
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "plan_already_consumed"})
        if (
            media_import_request.import_retry_target is not None
            and media_import_request.import_retry_target != previous_import_plan.media_import_request.import_retry_target
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "retry_target_changed"})
        if media_import_request.imported_media_type != previous_import_plan.media_import_request.imported_media_type or (
            previous_import_plan.media_import_request.import_retry_target is None
            and media_import_request.append_target_sequence != previous_import_plan.media_import_request.append_target_sequence
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "plan_target_changed"})
        if base_import_preview_id is not None:
            if not previous_import_plan.is_native_selection:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            selected_import_entries = previous_import_plan.import_entry_snapshots
        else:
            entries_by_source_index = {
                import_entry_snapshot.input_source_index: import_entry_snapshot
                for import_entry_snapshot in previous_import_plan.import_entry_snapshots
            }
            try:
                selected_import_entries = tuple(
                    entries_by_source_index[selected_source_index]
                    for selected_source_index in media_import_request.import_source_spec.selected_plan_indices
                )
            except KeyError:
                raise AstroPhotoError(
                    ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "plan_selection_out_of_range"}
                ) from None
        if previous_import_plan.asset_import_origin == "library_copy":
            library_source_checks_by_item = _load_library_checks(media_runtime_service, selected_import_entries)
            for import_entry_snapshot in selected_import_entries:
                _verify_library_source(media_runtime_service, import_entry_snapshot, library_source_checks_by_item)
        import_source_snapshots = [
            _ImportSourceSnapshot(
                import_entry_snapshot.source_file_path,
                import_entry_snapshot.source_file_name,
                import_entry_snapshot.browser_upload_id,
                import_entry_snapshot.source_asset_id,
                import_entry_snapshot.source_file_id,
                import_entry_snapshot.source_row_version,
                import_entry_snapshot.library_source_summary,
                import_entry_snapshot.input_source_index,
                import_entry_snapshot.source_file_fingerprint,
                import_entry_snapshot.media_probe_result,
                is_path_admitted=import_entry_snapshot.browser_upload_id is not None,
                import_unit_index=import_entry_snapshot.import_unit_index,
                source_sequence_name=import_entry_snapshot.target_asset_name,
            )
            for import_entry_snapshot in selected_import_entries
        ]
        media_import_request = media_import_request.model_copy(
            update={
                "source_order_mode": "explicit",
                "import_retry_target": previous_import_plan.media_import_request.import_retry_target,
            }
        )
        ignored_file_count = previous_import_plan.ignored_file_count
        asset_import_origin = previous_import_plan.asset_import_origin
        if base_import_preview_id is not None:
            additional_import_sources = _resolve_import_sources(media_runtime_service, media_import_request.import_source_spec)
            if media_import_request.imported_media_type == "sequence":
                last_unit_index = max((selected_import_entry.import_unit_index for selected_import_entry in selected_import_entries), default=0)
                next_unit_index = last_unit_index + int(should_start_new_sequence)
                existing_sequence_name = next(
                    (selected_import_entry.target_asset_name for selected_import_entry in selected_import_entries
                     if selected_import_entry.import_unit_index == next_unit_index),
                    None,
                )
                additional_import_sources = [
                    replace(additional_source_snapshot, import_unit_index=next_unit_index, source_sequence_name=existing_sequence_name)
                    for additional_source_snapshot in additional_import_sources
                ]
            import_source_snapshots.extend(additional_import_sources)

    else:
        import_source_snapshots = _resolve_import_sources(media_runtime_service, media_import_request.import_source_spec)
    if media_import_request.sequence_import_groups:
        grouped_source_snapshots = list(import_source_snapshots)
        for import_unit_index, sequence_group_input in enumerate(media_import_request.sequence_import_groups):
            for selected_source_index in sequence_group_input.selected_source_indices:
                grouped_source_snapshots[selected_source_index] = replace(
                    grouped_source_snapshots[selected_source_index], import_unit_index=import_unit_index,
                    source_sequence_name=sequence_group_input.sequence_display_name,
                )
        import_source_snapshots = grouped_source_snapshots
    selected_input_count = len(import_source_snapshots) + (ignored_file_count if is_native_selection else 0)
    if selected_input_count > media_runtime_settings.max_plan_items:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "media_plan_limit"})

    is_deferred_selection = (
        (previous_import_plan.is_deferred_selection if previous_import_plan else should_defer_probe)
        and asset_import_origin == "imported"
        and media_import_request.import_retry_target is None
        and media_import_request.append_target_sequence is None
        and not isinstance(media_import_request.import_source_spec, UploadedFileSource)
    )
    ignored_source_names = list(previous_import_plan.ignored_source_names) if previous_import_plan else []
    if is_deferred_selection:
        supported_source_extensions = get_media_suffixes(media_import_request.imported_media_type == "video")
        selected_source_entries = []
        for candidate_source_entry in import_source_snapshots:
            if candidate_source_entry.source_file_path.suffix.lower() in supported_source_extensions:
                selected_source_entries.append(candidate_source_entry)
            else:
                ignored_source_names.append(candidate_source_entry.source_file_name)
                ignored_file_count += 1
        import_source_snapshots = selected_source_entries
    if media_import_request.import_retry_target is not None:
        media_import_request, equipment_basis_snapshot, original_unit_file_count = _build_retry_request(
            media_runtime_service, media_import_request, operation_caller_scope, asset_import_origin
        )
    import_blocker_codes: list[str] = []
    append_target_snapshot = _load_append_target(media_runtime_service, media_import_request)
    if (
        append_target_snapshot is not None
        and media_import_request.is_asset_calibrated is not MISSING
        and (
            asset_import_origin != "library_copy"
            or media_import_request.is_asset_calibrated is not append_target_snapshot.is_asset_calibrated
        )
    ):
        raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, public_error_details={"reason": "configuration_conflict"})
    if asset_import_origin == "library_copy":
        asset_source_summaries = [
            selected_import_source_snapshot.library_source_summary or {} for selected_import_source_snapshot in import_source_snapshots
        ]
        if media_import_request.imported_media_type == "sequence":
            sequence_source_configurations = {
                _read_source_configuration(library_source_summary_item) for library_source_summary_item in asset_source_summaries
            }
            source_calibration_states = {
                library_source_summary_item.get("is_calibrated") for library_source_summary_item in asset_source_summaries
            }
            if append_target_snapshot is not None:
                sequence_source_configurations.add(append_target_snapshot.sequence_configuration_key)
                source_calibration_states.add(append_target_snapshot.is_asset_calibrated)
            known_calibration_states = source_calibration_states - {None}
            if len(sequence_source_configurations) != 1 or len(known_calibration_states) > 1:
                raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, public_error_details={"reason": "configuration_conflict"})
            if known_calibration_states and None in source_calibration_states:
                required_calibration_state = next(iter(known_calibration_states))
                if append_target_snapshot is not None and append_target_snapshot.is_asset_calibrated is None:
                    import_blocker_codes.append("declare_target_calibration")
                elif media_import_request.is_asset_calibrated is not required_calibration_state:
                    import_blocker_codes.append("confirm_calibrated" if required_calibration_state else "confirm_uncalibrated")
        if append_target_snapshot is None:
            shared_import_defaults = _build_shared_import_defaults(asset_source_summaries)
        plan_prefill_sources = _collect_prefill_sources(import_source_snapshots)

    if not is_deferred_selection and media_import_request.source_order_mode == "natural":
        import_source_snapshots.sort(key=lambda import_source_snapshot: _build_natural_key(import_source_snapshot.source_file_name))
    requested_asset_names = _allocate_asset_names(
        media_import_request,
        import_source_snapshots,
        append_asset_name=append_target_snapshot.sequence_asset_name if append_target_snapshot else None,
    )
    occupied_asset_names: set[str] = set()
    if not is_deferred_selection and append_target_snapshot is None:
        occupied_asset_names = _load_occupied_asset_names(media_runtime_service, media_import_request.imported_media_type)
        occupied_asset_names.update(
            media_runtime_service.managed_media_paths.list_asset_directory_names(media_import_request.imported_media_type)
        )
    directory_names_by_unit: dict[int, str] = {}
    reserved_file_names_by_unit: dict[int, set[str]] = {}
    sequence_image_layouts_by_unit: dict[int, set[tuple[int | None, int | None, int | None]]] = {}
    import_entry_snapshots: list[_ImportEntrySnapshot] = []
    planned_import_items: list[ImportPlanItem] = []
    import_warning_codes: list[str] = []
    total_estimated_output_bytes = 0
    has_unknown_video_size = False
    first_index_by_identity: dict[tuple[object, ...], int] = {}
    if is_deferred_selection:
        equipment_basis_snapshot = None
    elif media_import_request.import_retry_target is None:
        try:
            equipment_basis_snapshot = capture_equipment_basis(
                media_runtime_service.database_transaction_manager, media_import_request, import_warning_codes
            )
        except AstroPhotoError as raised_operation_error:
            equipment_basis_snapshot = None
            import_blocker_codes.append(raised_operation_error.application_error_code.value.lower())

    for source_offset_index, (import_source_snapshot, target_asset_name) in enumerate(
        zip(import_source_snapshots, requested_asset_names, strict=True)
    ):
        is_retained_source = previous_import_plan is not None and import_source_snapshot.input_source_index is not None
        if is_deferred_selection:
            source_file_fingerprint = import_source_snapshot.source_file_fingerprint or media_reading_service.read_source_fingerprint(
                import_source_snapshot.source_file_path
            )
            media_probe_result = decoding.MediaProbeResult(
                "checking",
                "unknown",
                "ser" if media_import_request.imported_media_type == "video" else ZARR_IMAGE_SUFFIX[1:],
                None,
                None,
                None,
                {},
                None,
                (),
                (),
                None,
            )
        else:
            source_file_fingerprint, media_probe_result = _inspect_import_source(import_source_snapshot, media_import_request)
        if (
            not is_retained_source
            and media_probe_result.source_file_format == "unknown"
            and _is_known_nonmedia(import_source_snapshot.source_file_name)
        ):
            ignored_file_count += 1
            if is_native_selection:
                ignored_source_names.append(import_source_snapshot.source_file_name)
            continue
        source_identity_key = _build_source_identity_key(import_source_snapshot, source_file_fingerprint)
        duplicate_source_index = first_index_by_identity.get(source_identity_key)
        if is_native_selection and duplicate_source_index is not None:
            ignored_source_names.append(import_source_snapshot.source_file_name)
            ignored_file_count += 1
            continue
        plan_item_index = len(import_entry_snapshots)
        input_source_index = import_source_snapshot.input_source_index
        if input_source_index is None:
            input_source_index = plan_item_index if is_native_selection else source_offset_index
        if duplicate_source_index is None:
            first_index_by_identity[source_identity_key] = input_source_index
        import_unit_index = import_source_snapshot.import_unit_index if media_import_request.imported_media_type == "sequence" else plan_item_index
        unique_asset_name = directory_names_by_unit.get(import_unit_index)
        if unique_asset_name is None:
            if append_target_snapshot is not None:
                unique_asset_name = target_asset_name
            else:
                unique_asset_name = media_runtime_service.managed_media_paths.allocate_asset_directory_name(
                    target_asset_name, occupied_storage_names=occupied_asset_names
                )
                occupied_asset_names.add(unique_asset_name.casefold())
            directory_names_by_unit[import_unit_index] = unique_asset_name
            reserved_file_names_by_unit[import_unit_index] = (
                {reserved_file_name.casefold() for reserved_file_name in append_target_snapshot.file_identities_by_name}
                if append_target_snapshot is not None
                else set()
            )
        item_blocker_codes = list(media_probe_result.probe_blocker_codes)
        if is_retained_source and import_source_snapshot.source_file_fingerprint != source_file_fingerprint:
            item_blocker_codes.append("source_changed")
        item_estimated_output_bytes = media_probe_result.estimated_output_bytes
        if media_probe_result.import_media_action == "to_ser":
            has_unknown_video_size |= item_estimated_output_bytes is None
            decoded_frame_bytes = media_probe_result.estimated_decoded_bytes
            if (
                decoded_frame_bytes is None
                or decoded_frame_bytes > media_runtime_service.media_operation_runner.media_runtime_settings.max_decoded_bytes
            ):
                item_blocker_codes.append("decoded_memory_limit")
        elif _is_image_budget_required(media_probe_result):
            decoded_image_bytes = media_probe_result.estimated_decoded_bytes
            if decoded_image_bytes is None or decoded_image_bytes > min(
                media_runtime_settings.max_decoded_bytes, media_runtime_settings.import_pixel_budget_bytes
            ):
                item_blocker_codes.append("decoded_memory_limit")
        if duplicate_source_index is not None and not media_import_request.should_keep_duplicates:
            item_blocker_codes.append("duplicate_requires_selection")
        managed_media_facts = media_probe_result.media_probe_facts
        if media_import_request.imported_media_type == "sequence" and managed_media_facts is not None:
            frame_image_layout = (
                managed_media_facts.image_width_pixels,
                managed_media_facts.image_height_pixels,
                managed_media_facts.image_channel_count,
            )
            sequence_image_layouts_by_unit.setdefault(import_unit_index, set()).add(frame_image_layout)
            if append_target_snapshot is not None and append_target_snapshot.frame_image_layouts != {frame_image_layout}:
                item_blocker_codes.append("image_structure_conflict")
        if item_estimated_output_bytes is not None:
            total_estimated_output_bytes += item_estimated_output_bytes
        target_file_extension = ".ser" if media_import_request.imported_media_type == "video" else ZARR_IMAGE_SUFFIX
        try:
            stored_file_name = media_runtime_service.managed_media_paths.allocate_stored_filename(
                import_source_snapshot.source_file_path.name
                if import_source_snapshot.source_asset_id is not None
                else import_source_snapshot.source_file_name,
                target_file_extension=target_file_extension,
                occupied_storage_names=reserved_file_names_by_unit[import_unit_index],
            )
            reserved_file_names_by_unit[import_unit_index].add(stored_file_name.casefold())
        except (OSError, ValueError):
            stored_file_name = None
            item_blocker_codes.append("invalid_filename")
        import_blocker_codes.extend(item_blocker_codes)
        import_entry_snapshots.append(
            _ImportEntrySnapshot(
                input_source_index,
                plan_item_index,
                import_unit_index,
                import_source_snapshot.source_file_path,
                import_source_snapshot.source_file_name,
                import_source_snapshot.browser_upload_id,
                source_file_fingerprint,
                media_probe_result,
                unique_asset_name,
                stored_file_name,
                import_source_snapshot.source_asset_id,
                import_source_snapshot.source_file_id,
                import_source_snapshot.source_row_version,
                import_source_snapshot.library_source_summary,
            )
        )
        planned_import_items.append(
            ImportPlanItem(
                source_index=input_source_index,
                unit_index=import_unit_index,
                name=import_source_snapshot.source_file_name,
                asset_name=unique_asset_name,
                stored_filename=stored_file_name,
                duplicate_of=duplicate_source_index,
                source_format=media_probe_result.source_file_format,
                action=media_probe_result.import_media_action,
                internal_format=media_probe_result.internal_file_format,
                estimated_output_bytes=item_estimated_output_bytes,
                warnings=list(media_probe_result.probe_warning_codes),
                blockers=item_blocker_codes,
                pixel_representation=media_probe_result.pixel_value_representation,
                source_bit_depth=media_probe_result.source_sample_bit_depth,
                linearity=media_probe_result.pixel_linearity_mode,
                processing_evidence=[],
            )
        )
        import_warning_codes.extend(media_probe_result.probe_warning_codes)

    if any(len(sequence_image_layouts) > 1 for sequence_image_layouts in sequence_image_layouts_by_unit.values()):
        import_blocker_codes.append("image_structure_conflict")
    if media_import_request.import_retry_target is not None:
        if len(directory_names_by_unit) != 1:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_unit_count_mismatch"})
        if len(import_entry_snapshots) != original_unit_file_count:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "retry_plan_file_count_mismatch"})
    if not import_entry_snapshots:
        import_blocker_codes.append("no_importable_media")
    import_preview_id = uuid.uuid4().hex
    current_utc_time = datetime.now(UTC)
    import_plan_snapshot = _ImportPlanSnapshot(
        runtime_media_settings=media_runtime_settings,
        import_preview_id=import_preview_id,
        operation_caller_scope=operation_caller_scope,
        preview_created_at=current_utc_time,
        media_import_request=media_import_request,
        import_entry_snapshots=tuple(import_entry_snapshots),
        ignored_file_count=ignored_file_count,
        ignored_source_names=tuple(ignored_source_names),
        is_deferred_selection=is_deferred_selection,
        is_native_selection=is_native_selection,
        planned_import_items=tuple(planned_import_items),
        import_blocker_codes=tuple(dict.fromkeys(import_blocker_codes)),
        import_warning_codes=tuple(dict.fromkeys(import_warning_codes)),
        estimated_peak_bytes=total_estimated_output_bytes if total_estimated_output_bytes and not has_unknown_video_size else None,
        available_storage_bytes=None,
        asset_import_origin=asset_import_origin,
        equipment_basis_snapshot=equipment_basis_snapshot,
        append_target_id=append_target_snapshot.sequence_asset_id if append_target_snapshot else None,
        append_target_version=append_target_snapshot.asset_row_version if append_target_snapshot else None,
        append_before_count=append_target_snapshot.existing_frame_count if append_target_snapshot else None,
        target_append_manifest=tuple(sorted(append_target_snapshot.file_identities_by_name.items())) if append_target_snapshot else (),
        prefilled_import_defaults=shared_import_defaults,
        prefill_asset_sources=plan_prefill_sources,
    )
    import_plan_snapshot = plan_storage_locations(
        media_runtime_service, import_plan_snapshot, append_target_snapshot.storage_location_id if append_target_snapshot else None
    )
    with media_runtime_service._media_state_lock:
        _remove_expired_import_plans(media_runtime_service, current_utc_time)
        if previous_import_plan is not None and (
            media_runtime_service._import_plans_by_id.get(previous_import_plan.import_preview_id) is not previous_import_plan
            or previous_import_plan.import_preview_id in media_runtime_service.pending_import_submissions
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "plan_already_consumed"})
        media_runtime_service._import_plans_by_id[import_preview_id] = import_plan_snapshot
        # Keep the original picker draft usable until the client receives every page of its replacement.
        if previous_import_plan is not None and base_import_preview_id is None:
            del media_runtime_service._import_plans_by_id[previous_import_plan.import_preview_id]
            release_unclaimed_uploads(
                media_runtime_service, previous_import_plan.collect_upload_ids() - import_plan_snapshot.collect_upload_ids()
            )
    return _project_import_plan(media_runtime_service, import_plan_snapshot)


def _inspect_import_source(
    import_source_snapshot: _ImportSourceSnapshot, media_import_request: MediaImportInput
) -> tuple[MediaFileIdentity | None, decoding.MediaProbeResult]:
    """Inspect one source while reusing an admitted identity or probing changed content.

    Args:
        import_source_snapshot: Resolved import source description.
        media_import_request: Validated import request supplied by the caller.
    """
    if import_source_snapshot.source_asset_id is not None:
        # The library checkpoint already verified the registered file and version.
        return import_source_snapshot.source_file_fingerprint, import_source_snapshot.media_probe_result
    try:
        source_file_fingerprint = (
            media_reading_service.read_authorized_source_identity(
                import_source_snapshot.source_file_path,
                is_single_link_required=bool(
                    import_source_snapshot.source_file_fingerprint and import_source_snapshot.source_file_fingerprint.image_part_identities
                ),
            )
            if import_source_snapshot.is_path_admitted
            else media_reading_service.read_source_fingerprint(import_source_snapshot.source_file_path)
        )
        if import_source_snapshot.browser_upload_id and import_source_snapshot.source_file_fingerprint != source_file_fingerprint:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "source_changed"})
        if (
            import_source_snapshot.source_file_fingerprint == source_file_fingerprint
            and import_source_snapshot.media_probe_result is not None
        ):
            return source_file_fingerprint, import_source_snapshot.media_probe_result
        return source_file_fingerprint, decoding.probe_media_input(
            import_source_snapshot.source_file_path,
            media_import_request.imported_media_type,
            original_file_name=import_source_snapshot.source_file_name,
        )
    except (OSError, ValueError) as raised_operation_error:
        if import_source_snapshot.browser_upload_id:
            raise AstroPhotoError(
                ApplicationErrorCode.RESOURCE_NOT_FOUND, public_error_details={"reason": "upload_expired_or_unavailable"}
            ) from raised_operation_error
        return None, create_blocked_probe("unknown", "unreadable")


def _build_retry_request(
    media_runtime_service: MediaLibraryService,
    media_import_request: MediaImportInput,
    operation_caller_scope: OperationCallerScope,
    asset_import_origin: AssetOriginKind,
) -> tuple[MediaImportInput, EquipmentAssociationBasisInput | None, int]:
    """Rebuild retry metadata from the bound operation and original request.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_import_request: Validated import request supplied by the caller.
        operation_caller_scope: Caller scope that owns the preview or operation.
        asset_import_origin: Origin category assigned to the imported asset.
    """
    retry_target_binding = media_import_request.import_retry_target
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = _load_owned_import_operation(
            database_read_session, retry_target_binding.source_operation_identifier, operation_caller_scope
        )
        import_unit_groups_by_index = _group_import_units(
            database_read_session, media_operation_record.media_operation_id, [retry_target_binding.failed_unit_index]
        )
        retry_eligibility_decision = _check_import_retry_units(
            media_operation_record, import_unit_groups_by_index=import_unit_groups_by_index
        )
        if retry_eligibility_decision.operation_refusal_reason == "project_target_retired":
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "project_target_retired"})
        if (
            retry_eligibility_decision.operation_refusal_reason is not None
            or retry_target_binding.failed_unit_index not in retry_eligibility_decision.retryable_unit_indices
        ):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "units_not_retryable"})
        original_unit_file_count = len(import_unit_groups_by_index[retry_target_binding.failed_unit_index])
        media_operation_receipt = media_operation_record.media_operation_receipt
        original_asset_origin = (media_operation_receipt or {}).get("origin")
        is_origin_allowed = asset_import_origin == original_asset_origin or (
            asset_import_origin == "imported" and original_asset_origin == "workflow"
        )
        if not is_origin_allowed or media_import_request.imported_media_type != media_operation_receipt["request_metadata"]["media_type"]:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "retry_target_changed"})
        operation_request_metadata = dict(media_operation_receipt["request_metadata"])
        operation_request_metadata.pop("project_target", None)
        operation_request_metadata.pop("sequence_names", None)
        operation_request_metadata.pop("sequence_groups", None)
        rebuilt_import_request = MediaImportInput.model_validate(
            {
                **operation_request_metadata,
                "source": media_import_request.import_source_spec,
                "retry_for": retry_target_binding,
                "order": media_import_request.source_order_mode,
            }
        )
        if (
            media_import_request.append_target_sequence is not None
            and media_import_request.append_target_sequence != rebuilt_import_request.append_target_sequence
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "retry_target_changed"})
        stored_equipment_basis = media_operation_receipt["equipment_basis"]
        return (
            rebuilt_import_request,
            EquipmentAssociationBasisInput.model_validate(stored_equipment_basis) if stored_equipment_basis else None,
            original_unit_file_count,
        )


def read_import_plan(
    media_runtime_service: MediaLibraryService,
    import_preview_id: str,
    *,
    operation_page_cursor: str | None = None,
    maximum_page_import_item_count: int = _DEFAULT_PREVIEW_ITEM_COUNT,
    operation_caller_scope: OperationCallerScope = "workbench",
) -> AssetImportPlanRecord:
    """Project one authorized page of a live import preview.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_preview_id: Identifier of a live import preview.
        operation_page_cursor: Opaque cursor marking the next plan or operation page.
        maximum_page_import_item_count: Maximum number of plan items returned on this page.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    import_plan_snapshot = _load_owned_import_plan(media_runtime_service, import_preview_id, operation_caller_scope)
    if operation_page_cursor is None and import_plan_snapshot.import_location_options and import_plan_snapshot.consumed_operation_id is None:
        updated_import_snapshot = plan_storage_locations(
            media_runtime_service, import_plan_snapshot,
            import_plan_snapshot.import_entry_snapshots[0].storage_location_id if import_plan_snapshot.append_target_id else None,
        )
        with media_runtime_service._media_state_lock:
            if (media_runtime_service._import_plans_by_id.get(import_preview_id) is not import_plan_snapshot
                or import_preview_id in media_runtime_service.pending_import_submissions):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            media_runtime_service._import_plans_by_id[import_preview_id] = updated_import_snapshot
            import_plan_snapshot = updated_import_snapshot
    page_start_index = _decode_plan_cursor(import_preview_id, operation_page_cursor)
    page_end_index = page_start_index + maximum_page_import_item_count
    return _project_import_plan(
        media_runtime_service, import_plan_snapshot, page_start_index=page_start_index, page_end_index=page_end_index
    )


def cancel_import_plan(
    media_runtime_service: MediaLibraryService, import_preview_id: str, *, operation_caller_scope: OperationCallerScope
) -> None:
    """Remove one unconsumed preview without extending its expiry.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_preview_id: Identifier of a live import preview.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    with media_runtime_service._media_state_lock:
        import_plan_snapshot = media_runtime_service._import_plans_by_id.get(import_preview_id)
        if import_plan_snapshot is None:
            return
        if import_plan_snapshot.operation_caller_scope != operation_caller_scope:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if import_plan_snapshot.consumed_operation_id is not None or import_preview_id in media_runtime_service.pending_import_submissions:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "plan_already_consumed"})
        del media_runtime_service._import_plans_by_id[import_preview_id]


def _project_import_plan(
    media_runtime_service: MediaLibraryService,
    import_plan_snapshot: _ImportPlanSnapshot,
    *,
    page_start_index: int = 0,
    page_end_index: int | None = None,
) -> AssetImportPlanRecord:
    """Project an import snapshot into a page of public plan fields.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        page_start_index: Inclusive start index for the projected plan page.
        page_end_index: Exclusive end index for the projected plan page.
    """
    page_end_index = min(
        page_end_index if page_end_index is not None else len(import_plan_snapshot.planned_import_items),
        len(import_plan_snapshot.planned_import_items),
    )
    next_page_cursor = (
        _encode_plan_cursor(import_plan_snapshot.import_preview_id, page_end_index)
        if page_end_index < len(import_plan_snapshot.planned_import_items)
        else None
    )
    public_plan_state = "blocked" if import_plan_snapshot.import_blocker_codes else "ready"
    append_target_summary = None
    if import_plan_snapshot.append_target_id is not None:
        existing_frame_count = import_plan_snapshot.append_before_count or 0
        append_target_summary = {
            "asset_id": import_plan_snapshot.append_target_id,
            "expected_version": import_plan_snapshot.append_target_version,
            "before_count": existing_frame_count,
            "added_count": len(import_plan_snapshot.import_entry_snapshots),
            "after_count": existing_frame_count + len(import_plan_snapshot.import_entry_snapshots),
        }
    proposed_locations_by_unit = {
        selected_import_entry.import_unit_index: selected_import_entry for selected_import_entry in
        import_plan_snapshot.import_entry_snapshots[page_start_index:page_end_index]
    }
    return AssetImportPlanRecord(
        import_location_options=list(import_plan_snapshot.import_location_options),
        recommended_location_targets=[
            ImportLocationTarget(unit_index=import_unit_index, storage_location_id=selected_import_entry.storage_location_id,
                                 expected_version=selected_import_entry.location_row_version)
            for import_unit_index, selected_import_entry in proposed_locations_by_unit.items()
        ] if import_plan_snapshot.import_location_options else [],
        is_reference_size_large=import_plan_snapshot.is_reference_size_large,
        import_preview_identifier=import_plan_snapshot.import_preview_id,
        import_plan_state=public_plan_state,
        imported_media_type=import_plan_snapshot.media_import_request.imported_media_type,
        ignored_source_count=import_plan_snapshot.ignored_file_count,
        ignored_names=list(import_plan_snapshot.ignored_source_names) if not page_start_index else [],
        selected_bytes=sum(
            selected_import_entry.source_file_fingerprint.media_size_bytes
            for selected_import_entry in import_plan_snapshot.import_entry_snapshots
            if selected_import_entry.source_file_fingerprint is not None
        )
        if not page_start_index
        else 0,
        input_file_count=len(import_plan_snapshot.import_entry_snapshots) + import_plan_snapshot.ignored_file_count,
        planned_asset_count=import_plan_snapshot.planned_asset_count,
        estimated_peak_bytes=import_plan_snapshot.estimated_peak_bytes,
        available_storage_bytes=import_plan_snapshot.available_storage_bytes,
        is_import_allowed=public_plan_state == "ready",
        import_plan_blocker_messages=list(import_plan_snapshot.import_blocker_codes),
        import_plan_warning_messages=list(import_plan_snapshot.import_warning_codes),
        expires_at_utc=_format_utc_timestamp(
            import_plan_snapshot.preview_created_at + media_runtime_service.media_runtime_settings.import_preview_lifetime
        ),
        equipment_resolution_basis=import_plan_snapshot.build_equipment_basis_payload(),
        import_plan_item_records=list(import_plan_snapshot.planned_import_items[page_start_index:page_end_index]),
        total_item_count=len(import_plan_snapshot.planned_import_items),
        next_page_cursor=next_page_cursor,
        sequence_append_target=append_target_summary,
        prefill_initial_values=import_plan_snapshot.prefilled_import_defaults,
        prefill_source_records=list(import_plan_snapshot.prefill_asset_sources),
    )


def _load_import_plan(media_runtime_service: MediaLibraryService, import_preview_id: str) -> _ImportPlanSnapshot:
    """Load an unexpired import plan owned by the runtime.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_preview_id: Identifier of a live import preview.
    """
    with media_runtime_service._media_state_lock:
        import_plan_snapshot = media_runtime_service._import_plans_by_id.get(import_preview_id)
        if import_plan_snapshot is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        import_preview_lifetime = media_runtime_service.media_runtime_settings.import_preview_lifetime
        if datetime.now(UTC) - import_plan_snapshot.preview_created_at > import_preview_lifetime:
            media_runtime_service._import_plans_by_id.pop(import_preview_id, None)
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        return import_plan_snapshot


def _load_owned_import_plan(
    media_runtime_service: MediaLibraryService, import_preview_id: str, operation_caller_scope: OperationCallerScope
) -> _ImportPlanSnapshot:
    """Require a live caller-owned preview before reading, selecting or submitting it.

    Args:
        media_runtime_service: Library runtime holding the pending previews.
        import_preview_id: Identifier supplied by the caller.
        operation_caller_scope: Caller authorized to use the preview.
    """
    import_plan_snapshot = _load_import_plan(media_runtime_service, import_preview_id)
    if import_plan_snapshot.operation_caller_scope != operation_caller_scope:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    return import_plan_snapshot


def _build_library_sources(
    media_runtime_service: MediaLibraryService, library_source_request: LibraryImagesSource | SequenceFrameSource
) -> list[_ImportSourceSnapshot]:
    """Resolve library image or frame selections into verified source snapshots.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        library_source_request: Validated library image or sequence-frame selection supplied by the caller.
    """
    import_source_snapshots: list[_ImportSourceSnapshot] = []
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        if isinstance(library_source_request, LibraryImagesSource):
            selected_asset_ids = {
                library_source_request_item.target_asset_identifier
                for library_source_request_item in library_source_request.library_image_items
            }
            asset_records_by_id = {
                media_asset_record.media_asset_id: media_asset_record
                for media_asset_record in database_read_session.scalars(
                    select(MediaAssetRecord).where(MediaAssetRecord.media_asset_id.in_(selected_asset_ids))
                )
            }
            managed_file_rows_by_asset_id: dict[int, list[ManagedFileRecord]] = {}
            for managed_file_record in database_read_session.scalars(
                select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id.in_(selected_asset_ids))
            ):
                managed_file_rows_by_asset_id.setdefault(managed_file_record.media_asset_id, []).append(managed_file_record)
            for library_source_input in library_source_request.library_image_items:
                media_asset_record = asset_records_by_id.get(library_source_input.target_asset_identifier)
                if media_asset_record is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if media_asset_record.asset_media_type != "image":
                    raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "image_source_required"})
                if media_asset_record.asset_row_version != library_source_input.expected_asset_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                managed_file_records = managed_file_rows_by_asset_id.get(media_asset_record.media_asset_id, [])
                if len(managed_file_records) != 1:
                    raise AstroPhotoError(
                        ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "single_image_file_required"}
                    )
                managed_file_record = managed_file_records[0]
                import_source_snapshots.append(
                    _build_library_source(media_runtime_service.managed_media_paths, media_asset_record, managed_file_record)
                )
        else:
            media_asset_record = load_required_asset(database_read_session, library_source_request.target_asset_identifier)
            if media_asset_record.asset_media_type != "sequence":
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"reason": "sequence_source_required"})
            if media_asset_record.asset_row_version != library_source_request.expected_asset_version:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            managed_file_record = get_asset_file(
                database_read_session, media_asset_record.media_asset_id, library_source_request.target_file_identifier
            )
            if managed_file_record is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            import_source_snapshots.append(
                _build_library_source(media_runtime_service.managed_media_paths, media_asset_record, managed_file_record)
            )

    return import_source_snapshots


def _encode_plan_cursor(import_preview_id: str, next_item_offset: int) -> str:
    """Encode a preview-bound pagination offset for plan reads.

    Args:
        import_preview_id: Identifier of a live import preview.
        next_item_offset: First item on the next page of this preview.
    """
    cursor_payload_bytes = f"{import_preview_id}:{next_item_offset}".encode("ascii")
    return base64.urlsafe_b64encode(cursor_payload_bytes).decode("ascii").rstrip("=")


def _decode_plan_cursor(import_preview_id: str, operation_page_cursor: str | None) -> int:
    """Decode and validate a preview-bound pagination cursor.

    Args:
        import_preview_id: Identifier of a live import preview.
        operation_page_cursor: Opaque cursor marking the next plan or operation page.
    """
    if operation_page_cursor is None:
        return 0
    try:
        cursor_payload_text = base64.urlsafe_b64decode(operation_page_cursor + "=" * (-len(operation_page_cursor) % 4)).decode("ascii")
        decoded_preview_id, page_offset_text = cursor_payload_text.split(":", 1)
        if decoded_preview_id != import_preview_id or not page_offset_text.isdecimal():
            raise ValueError
        return int(page_offset_text)
    except ValueError:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, public_error_details={"fields": {"after": "invalid_cursor"}}) from None
