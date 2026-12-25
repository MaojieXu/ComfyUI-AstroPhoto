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
from ....domain.equipment import normalize_search_name_key
from ....domain.operations import OperationPhaseKind
from ....schemas.assets import AssetMetadataPatchInput
from ....storage.media import MediaFileIdentity, PublishedAssetDirectoryRecord, StagedAssetDirectoryRecord
from ....storage.media import deletions as media_deletion_service
from ....storage.media import publication as media_publication_service
from ...assets.equipment import apply_equipment_change
from ..decoding import MediaProbeFactsRecord
from ..imports.append import _append_sequence_unit
from ..imports.models import _ImportEntrySnapshot, _ImportPlanSnapshot
from ..imports.sources import _read_capture_value
from ..operations import (
    _mark_cleanup_pending,
    _OperationCancelledError,
    _set_operation_item,
    _update_operation_item,
    _update_operation_state,
)
from ..runner import MediaOperationControlState
from ..runtime import MediaLibraryService
from .generated import stage_import_members
from .prepare import ConversionRequestCallback


@dataclass(slots=True)
class _StagedImageUnitRecord:
    """Track one staged image unit through publication and registration."""

    unit_member_entries: list[_ImportEntrySnapshot]
    staged_asset_directory: StagedAssetDirectoryRecord
    expected_file_identities_by_name: dict[str, MediaFileIdentity] = field(default_factory=dict)
    converted_payloads_by_item: dict[int, tuple[MediaProbeFactsRecord, dict[str, object]]] = field(default_factory=dict)
    published_asset_directory: PublishedAssetDirectoryRecord | None = None


def _register_imported_asset(
    database_write_session,
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    expected_file_identities_by_name: dict[str, MediaFileIdentity],
    converted_payloads_by_item: dict[int, tuple[MediaProbeFactsRecord, dict[str, object]]],
) -> dict[str, object]:
    """Register one verified image unit and its committed item checkpoints.

    Args:
        database_write_session: Open write session that owns the database changes.
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        expected_file_identities_by_name: Expected physical identities indexed by stored filename.
        converted_payloads_by_item: Converted facts and metadata indexed by plan item index.
    """
    first_import_item = import_entry_snapshots[0]
    if first_import_item.target_asset_name is None:
        raise ValueError("Import plan has no Asset name")
    asset_provenance_inputs: list[AssetSourceInput] = []
    for import_entry_snapshot in import_entry_snapshots:
        if (
            import_entry_snapshot.source_asset_id is None
            or import_entry_snapshot.source_row_version is None
            or import_entry_snapshot.source_file_id is None
        ):
            continue
        source_asset_record = get_asset_record(database_write_session, import_entry_snapshot.source_asset_id)
        source_file_record = get_asset_file(
            database_write_session, import_entry_snapshot.source_asset_id, import_entry_snapshot.source_file_id
        )
        if (
            source_asset_record is None
            or source_file_record is None
            or source_asset_record.asset_row_version != import_entry_snapshot.source_row_version
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        asset_provenance_inputs.append(
            AssetSourceInput(
                source_asset_id=source_asset_record.media_asset_id,
                source_file_id=source_file_record.managed_file_id,
                source_summary_payload=import_entry_snapshot.library_source_summary or {},
            )
        )
    media_asset_record = MediaAssetRecord(
        asset_media_type=import_plan_snapshot.media_import_request.imported_media_type,
        media_asset_origin=import_plan_snapshot.asset_import_origin,
        media_asset_name=first_import_item.target_asset_name,
        asset_name_key=normalize_search_name_key(first_import_item.target_asset_name),
        media_asset_notes=import_plan_snapshot.media_import_request.asset_capture_notes,
        asset_frame_type=import_plan_snapshot.media_import_request.asset_frame_type,
        media_asset_role=import_plan_snapshot.media_import_request.asset_role_kind,
        is_asset_calibrated=(
            import_plan_snapshot.media_import_request.is_asset_calibrated
            if import_plan_snapshot.media_import_request.is_asset_calibrated is not MISSING
            else True
            if import_plan_snapshot.media_import_request.asset_role_kind == "master"
            else False
            if import_plan_snapshot.media_import_request.asset_role_kind == "capture"
            else None
        ),
        media_asset_target=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "capture_target_name"
        ),
        captured_at_utc=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "captured_at_timestamp"
        ),
        asset_exposure_seconds=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "exposure_duration_seconds"
        ),
        media_asset_gain=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "sensor_gain_value"
        ),
        media_asset_offset=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "sensor_offset_value"
        ),
        sensor_temperature_celsius=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "sensor_temperature_celsius"
        ),
        focal_length_mm=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "focal_length_millimeters"
        ),
        lens_aperture_number=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "relative_aperture_number"
        ),
        media_asset_iso=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "sensitivity_iso_value"
        ),
        sensor_binning_factor=_read_capture_value(
            import_plan_snapshot.media_import_request.capture_metadata_input, "pixel_binning_factor"
        ),
    )
    database_write_session.add(media_asset_record)
    database_write_session.flush()
    if import_plan_snapshot.equipment_basis_snapshot is not None:
        equipment_patch_fields: dict[str, object] = {
            "expected_version": media_asset_record.asset_row_version,
            "equipment_basis": import_plan_snapshot.equipment_basis_snapshot,
            "historical": import_plan_snapshot.media_import_request.is_historical_capture,
        }
        request_identifier_fields = (
            ("camera_id", "camera_profile_identifier"),
            ("primary_optics_id", "primary_optics_id"),
            ("equipment_setup_id", "equipment_setup_id"),
            ("filter_id", "filter_profile_identifier"),
        )
        for wire_field_name, request_field_name in request_identifier_fields:
            operation_field_value = getattr(import_plan_snapshot.media_import_request, request_field_name)
            if operation_field_value is not MISSING:
                equipment_patch_fields[wire_field_name] = operation_field_value
        apply_equipment_change(
            database_write_session, media_asset_record, AssetMetadataPatchInput.model_validate(equipment_patch_fields)
        )
    created_asset_result = {
        "asset_id": media_asset_record.media_asset_id,
        "media_type": media_asset_record.asset_media_type,
        "file_count": len(import_entry_snapshots),
        "row_version": media_asset_record.asset_row_version,
    }
    for item_position_index, import_entry_snapshot in enumerate(import_entry_snapshots):
        managed_media_facts, conversion_metadata_record = converted_payloads_by_item[import_entry_snapshot.plan_item_index]
        stored_file_name = import_entry_snapshot.stored_file_name or import_entry_snapshot.source_file_name
        source_file_identity = expected_file_identities_by_name[stored_file_name]
        database_write_session.add(
            ManagedFileRecord(
                media_asset_id=media_asset_record.media_asset_id,
                managed_file_position=item_position_index,
                managed_file_original_filename=import_entry_snapshot.source_file_name,
                managed_file_stored_filename=stored_file_name,
                stored_name_key=stored_file_name.casefold(),
                managed_file_format=managed_media_facts.media_file_format,
                managed_file_size_bytes=source_file_identity.media_size_bytes,
                image_width_pixels=managed_media_facts.image_width_pixels,
                image_height_pixels=managed_media_facts.image_height_pixels,
                image_channel_count=managed_media_facts.image_channel_count,
                managed_file_pixel_representation=managed_media_facts.pixel_value_representation,
                managed_file_bit_depth=managed_media_facts.sample_bit_depth,
                managed_file_sample_type=managed_media_facts.sample_data_type,
                managed_file_registered_fingerprint=source_file_identity.encode_file_identity(),
                managed_file_media_properties=managed_media_facts.media_format_properties,
                managed_file_conversion=conversion_metadata_record,
            )
        )
    database_write_session.flush()
    append_asset_sources(database_write_session, media_asset_record.media_asset_id, asset_provenance_inputs)
    for item_position_index, import_entry_snapshot in enumerate(import_entry_snapshots):
        stored_file_name = import_entry_snapshot.stored_file_name or import_entry_snapshot.source_file_name
        storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
            import_plan_snapshot.media_import_request.imported_media_type, first_import_item.target_asset_name, stored_file_name
        )
        update_media_operation_item(
            database_write_session,
            media_operation_id,
            import_entry_snapshot.plan_item_index,
            {
                "asset_id": media_asset_record.media_asset_id,
                "file_id": None,
                "stage": "committed",
                "error": None,
                "result": {**created_asset_result, "relative_key": storage_relative_key}
                if item_position_index == 0
                else {"relative_key": storage_relative_key},
            },
        )
    return created_asset_result


def _publish_import_unit(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    operation_control_state: MediaOperationControlState,
    take_conversion_callback: ConversionRequestCallback,
) -> dict[str, object]:
    """Publish and register one non-image unit, appending sequences when requested.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        operation_control_state: Shared cancellation and stop state for worker execution.
        take_conversion_callback: Callback returning a prefetched converted payload.
    """
    if not import_entry_snapshots:
        raise ValueError("An import unit must contain a file")
    first_import_item = import_entry_snapshots[0]
    if first_import_item.target_asset_name is None:
        raise ValueError("Import plan has no Asset name")
    if import_plan_snapshot.append_target_id is not None:
        return _append_sequence_unit(
            media_runtime_service,
            media_operation_id,
            import_plan_snapshot,
            import_entry_snapshots,
            operation_control_state,
            take_conversion_callback,
        )
    asset_stage_key = media_runtime_service.managed_media_paths.allocate_asset_stage_key(
        media_operation_id, first_import_item.import_unit_index
    )
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        update_media_operation(
            database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "preparing"}
        )
        _set_operation_item(
            database_write_transaction.database_write_session,
            media_operation_id,
            first_import_item.plan_item_index,
            operation_item_stage="preparing",
            operation_item_intent={
                "asset_stage_key": asset_stage_key,
                "asset_name": first_import_item.target_asset_name,
                "media_type": import_plan_snapshot.media_import_request.imported_media_type,
            },
        )
    staged_asset_directory = media_publication_service.create_asset_stage(
        media_runtime_service.managed_media_paths,
        media_operation_id,
        first_import_item.import_unit_index,
        import_plan_snapshot.media_import_request.imported_media_type,
        first_import_item.target_asset_name,
        requested_stage_key=asset_stage_key,
    )
    stage_directory_identity = {
        "device": staged_asset_directory.stage_directory_identity.storage_device_id,
        "inode": staged_asset_directory.stage_directory_identity.storage_file_number,
    }
    published_asset_directory: PublishedAssetDirectoryRecord | None = None
    converted_payloads_by_item: dict[int, tuple[MediaProbeFactsRecord, dict[str, object]]] = {}
    expected_file_identities_by_name: dict[str, MediaFileIdentity] = {}
    try:
        _update_operation_item(
            media_runtime_service,
            media_operation_id,
            first_import_item.plan_item_index,
            operation_item_stage="preparing",
            operation_item_intent={"asset_stage_identity": stage_directory_identity},
        )
        stage_import_members(
            media_runtime_service,
            import_plan_snapshot.runtime_media_settings,
            media_operation_id,
            import_entry_snapshots,
            operation_control_state,
            take_conversion_callback,
            staged_asset_directory,
            expected_file_identities_by_name,
            converted_payloads_by_item,
        )
        staged_asset_directory = replace(staged_asset_directory, staged_file_entries=tuple(expected_file_identities_by_name.items()))
        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError
        published_asset_directory = media_publication_service.publish_asset_stage(
            media_runtime_service.managed_media_paths, staged_asset_directory, expected_file_identities_by_name
        )
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
            if media_operation_record is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            created_asset_result = _register_imported_asset(
                database_write_transaction.database_write_session,
                media_runtime_service,
                media_operation_id,
                import_plan_snapshot,
                import_entry_snapshots,
                expected_file_identities_by_name,
                converted_payloads_by_item,
            )
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            if import_plan_snapshot.equipment_basis_snapshot is not None:
                database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
            # Item rows and Asset commit together. Materialize the receipt once at termination.
            update_media_operation(
                database_write_transaction.database_write_session,
                media_operation_id,
                {
                    "processed": media_operation_record.processed_item_count + len(import_entry_snapshots),
                    "target_asset_id": created_asset_result["asset_id"],
                },
            )
            database_write_transaction.write_receipt_reference = {
                "resource_id": created_asset_result["asset_id"],
                "operation_id": media_operation_id,
            }
        return created_asset_result
    except BaseException as original_operation_callable:
        if (
            not isinstance(original_operation_callable, AstroPhotoError)
            or original_operation_callable.application_error_code != ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            is_cleanup_pending = _rollback_import_asset_directory(
                media_runtime_service,
                media_operation_id,
                first_import_item.plan_item_index,
                staged_asset_directory,
                published_asset_directory,
                first_import_item.target_asset_name,
                import_plan_snapshot.media_import_request.imported_media_type,
                expected_file_identities_by_name,
            )
            if is_cleanup_pending:
                _mark_cleanup_pending(media_runtime_service, media_operation_id)
        else:
            _update_operation_state(
                media_runtime_service,
                media_operation_id,
                media_operation_status="unconfirmed",
                media_operation_phase="committing",
            )
        raise


class _AssetRegistrationConflictError(Exception):
    """Retry only the database step after a known item conflict and full rollback."""


class _BatchRecoveryRequiredError(RuntimeError):
    """Leave the running operation available to startup recovery."""


def _publish_image_batch(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    import_unit_entry_groups: list[list[_ImportEntrySnapshot]],
    operation_control_state: MediaOperationControlState,
    take_conversion_callback: ConversionRequestCallback,
    unit_failures_by_index: dict[int, tuple[Exception, OperationPhaseKind]],
    operation_stage_keys_by_unit: dict[int, str],
) -> int:
    """Stage, publish, and atomically register a bounded batch of image units.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        import_unit_entry_groups: Grouped entry lists consumed by one image batch.
        operation_control_state: Shared cancellation and stop state for worker execution.
        take_conversion_callback: Callback returning a prefetched converted payload.
        unit_failures_by_index: Known unit failures accumulated during a batch.
        operation_stage_keys_by_unit: Allocated stage keys indexed by unit.
    """
    planned_image_records: list[tuple[str, _ImportEntrySnapshot]] = []
    for unit_member_entries in import_unit_entry_groups:
        if len(unit_member_entries) != 1:
            raise ValueError("Image batches require one file per unit")
        first_import_item = unit_member_entries[0]
        if first_import_item.target_asset_name is None:
            raise ValueError("Import plan has no Asset name")
        planned_image_records.append((operation_stage_keys_by_unit[first_import_item.import_unit_index], first_import_item))
    staging_parent_directory = media_runtime_service.managed_media_paths.resolve_library_path(
        "runtime", "staging", "operations", str(media_operation_id)
    )
    media_runtime_service.managed_media_paths.ensure_media_directory(staging_parent_directory)
    staged_image_units: list[_StagedImageUnitRecord] = []
    for operation_stage_key, first_import_item in planned_image_records:
        try:
            staged_asset_directory = media_publication_service.create_asset_stage(
                media_runtime_service.managed_media_paths,
                media_operation_id,
                first_import_item.import_unit_index,
                import_plan_snapshot.media_import_request.imported_media_type,
                first_import_item.target_asset_name or "",
                requested_stage_key=operation_stage_key,
                is_parent_ready=True,
            )
        except Exception as raised_operation_error:
            unit_failures_by_index[first_import_item.import_unit_index] = (raised_operation_error, "preparing")
            continue
        staged_image_units.append(_StagedImageUnitRecord([first_import_item], staged_asset_directory))
    if not staged_image_units:
        return 0

    def rollback_staged_image_units(operation_work_items: list[_StagedImageUnitRecord]) -> None:
        """Roll back staged or rejected image units and persist cleanup-pending state.

        Args:
            operation_work_items: Operation-item rows belonging to the scenario.
        """
        is_cleanup_pending = False
        for operation_work_item in operation_work_items:
            is_cleanup_pending |= _rollback_import_asset_directory(
                media_runtime_service,
                media_operation_id,
                operation_work_item.unit_member_entries[0].plan_item_index,
                operation_work_item.staged_asset_directory,
                operation_work_item.published_asset_directory,
                operation_work_item.staged_asset_directory.media_asset_name,
                import_plan_snapshot.media_import_request.imported_media_type,
                operation_work_item.expected_file_identities_by_name,
            )
        if is_cleanup_pending:
            try:
                _mark_cleanup_pending(media_runtime_service, media_operation_id)
            except Exception as raised_operation_error:
                raise _BatchRecoveryRequiredError(f"Cannot persist cleanup for import {media_operation_id}") from raised_operation_error

    try:
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            update_media_operation(
                database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "preparing"}
            )
            for import_unit_entries in staged_image_units:
                first_import_item = import_unit_entries.unit_member_entries[0]
                _set_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    first_import_item.plan_item_index,
                    operation_item_stage="preparing",
                    operation_item_intent={
                        "asset_stage_identity": {
                            "device": import_unit_entries.staged_asset_directory.stage_directory_identity.storage_device_id,
                            "inode": import_unit_entries.staged_asset_directory.stage_directory_identity.storage_file_number,
                        }
                    },
                )
    except BaseException as raised_operation_error:
        if (
            isinstance(raised_operation_error, AstroPhotoError)
            and raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            _update_operation_state(
                media_runtime_service,
                media_operation_id,
                media_operation_status="unconfirmed",
                media_operation_phase="committing",
            )
        else:
            rollback_staged_image_units(staged_image_units)
        raise

    pending_image_records: list[_StagedImageUnitRecord] = []
    for item_position_index, import_unit_entries in enumerate(staged_image_units):
        if operation_control_state.is_stop_requested:
            rollback_staged_image_units(pending_image_records + staged_image_units[item_position_index:])
            raise _OperationCancelledError
        try:
            stage_import_members(
                media_runtime_service,
                import_plan_snapshot.runtime_media_settings,
                media_operation_id,
                import_unit_entries.unit_member_entries,
                operation_control_state,
                take_conversion_callback,
                import_unit_entries.staged_asset_directory,
                import_unit_entries.expected_file_identities_by_name,
                import_unit_entries.converted_payloads_by_item,
                should_persist_progress=False,
            )
            import_unit_entries.staged_asset_directory = replace(
                import_unit_entries.staged_asset_directory,
                staged_file_entries=tuple(import_unit_entries.expected_file_identities_by_name.items()),
            )
        except _OperationCancelledError:
            rollback_staged_image_units(pending_image_records + staged_image_units[item_position_index:])
            raise
        except Exception as raised_operation_error:
            rollback_staged_image_units([import_unit_entries])
            unit_failures_by_index[import_unit_entries.unit_member_entries[0].import_unit_index] = (raised_operation_error, "preparing")
            continue
        except BaseException:
            rollback_staged_image_units(pending_image_records + staged_image_units[item_position_index:])
            raise
        pending_image_records.append(import_unit_entries)
    if operation_control_state.is_stop_requested:
        rollback_staged_image_units(pending_image_records)
        raise _OperationCancelledError
    if not pending_image_records:
        return 0
    try:
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            update_media_operation(
                database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "publishing"}
            )
            for import_unit_entries in pending_image_records:
                first_import_item = import_unit_entries.unit_member_entries[0]
                stored_file_name = first_import_item.stored_file_name or first_import_item.source_file_name
                _set_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    first_import_item.plan_item_index,
                    operation_item_stage="publishing",
                    operation_result_payload={
                        "fingerprint": import_unit_entries.expected_file_identities_by_name[stored_file_name].encode_file_identity()
                    },
                )
        asset_publication_parent = media_runtime_service.managed_media_paths.resolve_asset_parent(
            import_plan_snapshot.media_import_request.imported_media_type
        )
        media_runtime_service.managed_media_paths.ensure_media_directory(asset_publication_parent)
    except BaseException as raised_operation_error:
        if (
            isinstance(raised_operation_error, AstroPhotoError)
            and raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            _update_operation_state(
                media_runtime_service,
                media_operation_id,
                media_operation_status="unconfirmed",
                media_operation_phase="committing",
            )
        else:
            rollback_staged_image_units(pending_image_records)
        raise
    published_image_units: list[_StagedImageUnitRecord] = []
    for item_position_index, import_unit_entries in enumerate(pending_image_records):
        if operation_control_state.is_stop_requested:
            rollback_staged_image_units(published_image_units + pending_image_records[item_position_index:])
            raise _OperationCancelledError
        try:
            import_unit_entries.published_asset_directory = media_publication_service.publish_asset_stage(
                media_runtime_service.managed_media_paths,
                import_unit_entries.staged_asset_directory,
                import_unit_entries.expected_file_identities_by_name,
                is_parent_ready=True,
            )
        except Exception as raised_operation_error:
            rollback_staged_image_units([import_unit_entries])
            unit_failures_by_index[import_unit_entries.unit_member_entries[0].import_unit_index] = (raised_operation_error, "publishing")
            continue
        published_image_units.append(import_unit_entries)
    if not published_image_units:
        return 0
    rejected_image_units: list[_StagedImageUnitRecord] = []

    def register_published_images(*, is_savepoint_isolated: bool) -> None:
        """Register published image units in one isolated database transaction.

        Args:
            is_savepoint_isolated: Whether each unit must register inside its own savepoint.
        """
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
            if media_operation_record is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            if media_operation_record.is_cancellation_requested or operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            processed_item_count = media_operation_record.processed_item_count
            last_asset_id: object = None
            for import_unit_entries in published_image_units:
                try:
                    with database_write_transaction.database_write_session.begin_nested() if is_savepoint_isolated else nullcontext():
                        created_asset_result = _register_imported_asset(
                            database_write_transaction.database_write_session,
                            media_runtime_service,
                            media_operation_id,
                            import_plan_snapshot,
                            import_unit_entries.unit_member_entries,
                            import_unit_entries.expected_file_identities_by_name,
                            import_unit_entries.converted_payloads_by_item,
                        )
                except (IntegrityError, AstroPhotoError) as raised_operation_error:
                    if isinstance(raised_operation_error, AstroPhotoError) and raised_operation_error.application_error_code not in (
                        ApplicationErrorCode.REVISION_CONFLICT,
                        ApplicationErrorCode.INVALID_REQUEST,
                        ApplicationErrorCode.RESOURCE_NOT_FOUND,
                    ):
                        raise
                    if not is_savepoint_isolated:
                        raise _AssetRegistrationConflictError from raised_operation_error
                    rejected_image_units.append(import_unit_entries)
                    unit_failures_by_index[import_unit_entries.unit_member_entries[0].import_unit_index] = (
                        raised_operation_error,
                        "publishing",
                    )
                    continue
                processed_item_count += 1
                last_asset_id = created_asset_result["asset_id"]
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            if last_asset_id is not None:
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY_IMAGES)
                if import_plan_snapshot.equipment_basis_snapshot is not None:
                    database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {"processed": processed_item_count, "target_asset_id": last_asset_id},
                )
                database_write_transaction.write_receipt_reference = {"resource_id": last_asset_id, "operation_id": media_operation_id}

    try:
        try:
            register_published_images(is_savepoint_isolated=False)
        except _AssetRegistrationConflictError:
            # A new session sees no state from the failed flush. Never replay file publication.
            register_published_images(is_savepoint_isolated=True)
    except BaseException as raised_operation_error:
        if (
            isinstance(raised_operation_error, AstroPhotoError)
            and raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            _update_operation_state(
                media_runtime_service,
                media_operation_id,
                media_operation_status="unconfirmed",
                media_operation_phase="committing",
            )
        else:
            rollback_staged_image_units(published_image_units)
        raise
    rollback_staged_image_units(rejected_image_units)
    return len(published_image_units) - len(rejected_image_units)


def _rollback_import_asset_directory(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    operation_item_index: int,
    staged_asset_directory: StagedAssetDirectoryRecord,
    published_asset_directory: PublishedAssetDirectoryRecord | None,
    target_asset_name: str,
    asset_media_type: AssetMediaType,
    expected_file_identities_by_name: dict[str, MediaFileIdentity],
) -> bool:
    """Remove an unpublished or rejected directory and report whether cleanup remains pending.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        operation_item_index: Zero-based index of one operation item.
        staged_asset_directory: Private operation-owned directory receiving staged files.
        published_asset_directory: Published directory record being removed or verified.
        target_asset_name: Registered target asset name for an append or image unit.
        asset_media_type: Media category represented by the asset.
        expected_file_identities_by_name: Expected physical identities indexed by stored filename.
    """
    try:
        if published_asset_directory is not None:
            cleanup_stage_key = media_runtime_service.managed_media_paths.allocate_removal_stage_key(media_operation_id)
            _update_operation_item(
                media_runtime_service,
                media_operation_id,
                operation_item_index,
                operation_item_stage="recovering",
                operation_item_intent={"cleanup_stage_key": cleanup_stage_key},
            )
            staged_removal_record = media_deletion_service.stage_asset_removal(
                media_runtime_service.managed_media_paths,
                asset_media_type,
                target_asset_name,
                media_operation_id,
                expected_file_identities_by_name,
                requested_stage_key=cleanup_stage_key,
                expected_directory_identity=published_asset_directory.published_directory_identity,
            )
            media_deletion_service.remove_staged_asset(media_runtime_service.managed_media_paths, staged_removal_record)
        else:
            media_publication_service.remove_asset_stage(
                media_runtime_service.managed_media_paths, staged_asset_directory, expected_file_identities_by_name
            )
        return False
    except Exception:
        return True
