"""Publish staged assets and register each verified unit with its operation checkpoints."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass, field, replace

from pydantic import MISSING
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.connection.transactions import DatabaseChangeScope
from ....database.models.assets import MediaAssetRecord
from ....database.repositories.assets import append_asset_sources
from ....database.repositories.media_operations import (
    get_media_operation,
    load_operation_checkpoint,
    update_media_operation,
    update_media_operation_item,
)
from ....domain.equipment import normalize_search_name_key
from ....domain.operations import OperationPhaseKind
from ....schemas.assets import AssetMetadataPatchInput
from ....storage.media import MediaFileIdentity, PublishedAssetDirectoryRecord, StagedAssetDirectoryRecord, StagedMediaFile
from ....storage.media import deletions as media_deletion_service
from ....storage.media import publication as media_publication_service
from ....storage.media.paths import OPERATION_STAGE_RELATIVE_PATH
from ...assets.equipment import apply_equipment_change
from ...assets.projections import CAPTURE_FIELD_BINDINGS
from ...storage.capacity import is_volume_full
from ..operations import (
    _mark_cleanup_pending,
    _mark_commit_unconfirmed,
    _OperationCancelledError,
    _set_operation_item,
    _update_operation_item,
)
from ..runner import MediaOperationControlState
from ..runtime import MediaLibraryService
from .append import _append_sequence_unit
from .generated import FileRegistrationFields, collect_staged_members, stage_import_members
from .models import PreparedImportFrameRecord, _ImportEntrySnapshot, _ImportPlanSnapshot
from .pause import ImportVolumeFullError
from .prepare import _measure_conversion_slots
from .registration import build_imported_file_record, load_import_source_inputs
from .sources import _read_capture_value


@dataclass(slots=True)
class _StagedImageUnitRecord:
    """Track one staged image unit through publication and registration."""

    unit_member_entries: list[_ImportEntrySnapshot]
    staged_asset_directory: StagedAssetDirectoryRecord
    expected_file_identities_by_name: dict[str, MediaFileIdentity] = field(default_factory=dict)
    registration_fields_by_item: dict[int, FileRegistrationFields] = field(default_factory=dict)
    published_asset_directory: PublishedAssetDirectoryRecord | None = None


def _register_imported_asset(
    database_write_session: Session,
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    target_asset_name: str,
    expected_file_identities_by_name: dict[str, MediaFileIdentity],
    registration_fields_by_item: dict[int, FileRegistrationFields],
) -> int:
    """Register a new image, sequence, or video and its committed item checkpoints.

    Args:
        database_write_session: Open write session that owns the database changes.
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        target_asset_name: Validated asset name used to publish the staged directory.
        expected_file_identities_by_name: Expected physical identities indexed by stored filename.
        registration_fields_by_item: Stored file facts and conversion metadata by plan item index.

    Returns:
        The asset ID to use in operation progress and commit confirmation.
    """
    asset_provenance_inputs = load_import_source_inputs(database_write_session, import_entry_snapshots)
    media_import_request = import_plan_snapshot.media_import_request
    is_asset_calibrated = media_import_request.is_asset_calibrated
    if is_asset_calibrated is MISSING:
        is_asset_calibrated = {"master": True, "capture": False}.get(media_import_request.asset_role_kind)
    media_asset_record = MediaAssetRecord(
        storage_location_id=import_entry_snapshots[0].storage_location_id,
        asset_media_type=media_import_request.imported_media_type,
        media_asset_origin=import_plan_snapshot.asset_import_origin,
        media_asset_name=target_asset_name,
        asset_name_key=normalize_search_name_key(target_asset_name),
        media_asset_notes=media_import_request.asset_capture_notes,
        asset_frame_type=media_import_request.asset_frame_type,
        media_asset_role=media_import_request.asset_role_kind,
        is_asset_calibrated=is_asset_calibrated,
        **{
            asset_attribute_name: _read_capture_value(media_import_request.capture_metadata_input, capture_field_name)
            for asset_attribute_name, capture_field_name in CAPTURE_FIELD_BINDINGS
        },
    )
    database_write_session.add(media_asset_record)
    database_write_session.flush()
    if import_plan_snapshot.equipment_basis_snapshot is not None:
        equipment_patch_fields: dict[str, object] = {
            "expected_version": media_asset_record.asset_row_version,
            "equipment_basis": import_plan_snapshot.equipment_basis_snapshot,
            "historical": media_import_request.is_historical_capture,
        }
        request_identifier_fields = (
            ("camera_id", "camera_profile_identifier"),
            ("primary_optics_id", "primary_optics_id"),
            ("equipment_setup_id", "equipment_setup_id"),
            ("filter_id", "filter_profile_identifier"),
        )
        for wire_field_name, request_field_name in request_identifier_fields:
            equipment_reference_id = getattr(media_import_request, request_field_name)
            if equipment_reference_id is not MISSING:
                equipment_patch_fields[wire_field_name] = equipment_reference_id
        apply_equipment_change(database_write_session, media_asset_record, AssetMetadataPatchInput.model_validate(equipment_patch_fields))
    created_asset_result = {
        "asset_id": media_asset_record.media_asset_id,
        "media_type": media_asset_record.asset_media_type,
        "file_count": len(import_entry_snapshots),
        "row_version": media_asset_record.asset_row_version,
    }
    for managed_file_position, import_entry_snapshot in enumerate(import_entry_snapshots):
        managed_media_facts, conversion_metadata_record = registration_fields_by_item[import_entry_snapshot.plan_item_index]
        stored_file_name = import_entry_snapshot.publication_file_name
        published_file_identity = expected_file_identities_by_name[stored_file_name]
        database_write_session.add(
            build_imported_file_record(
                media_asset_id=media_asset_record.media_asset_id,
                managed_file_position=managed_file_position,
                source_file_name=import_entry_snapshot.source_file_name,
                stored_file_name=stored_file_name,
                published_file_identity=published_file_identity,
                managed_media_facts=managed_media_facts,
                conversion_metadata_record=conversion_metadata_record,
            )
        )
    database_write_session.flush()
    append_asset_sources(database_write_session, media_asset_record.media_asset_id, asset_provenance_inputs)
    for unit_member_index, import_entry_snapshot in enumerate(import_entry_snapshots):
        storage_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
            media_import_request.imported_media_type,
            target_asset_name,
            import_entry_snapshot.publication_file_name,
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
                if unit_member_index == 0
                else {"relative_key": storage_relative_key},
            },
        )
    return media_asset_record.media_asset_id


def _publish_import_unit(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    operation_control_state: MediaOperationControlState,
) -> None:
    """Publish and register one non-image unit, appending sequences when requested.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        operation_control_state: Shared cancellation and stop state for worker execution.
    """
    if not import_entry_snapshots:
        raise ValueError("An import unit must contain a file")
    first_import_item = import_entry_snapshots[0]
    if first_import_item.target_asset_name is None:
        raise ValueError("Import plan has no Asset name")
    if import_plan_snapshot.append_target_id is not None:
        _append_sequence_unit(
            media_runtime_service,
            media_operation_id,
            import_plan_snapshot,
            import_entry_snapshots,
            first_import_item.target_asset_name,
            operation_control_state,
        )
        return
    retained_stage_directory = import_plan_snapshot.retained_stage_directory
    asset_stage_key = retained_stage_directory.directory_stage_key if retained_stage_directory else media_runtime_service.managed_media_paths.allocate_asset_stage_key(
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
    staged_asset_directory = retained_stage_directory or media_publication_service.create_asset_stage(
        media_runtime_service.managed_media_paths,
        media_operation_id,
        first_import_item.import_unit_index,
        import_plan_snapshot.media_import_request.imported_media_type,
        first_import_item.target_asset_name,
        requested_stage_key=asset_stage_key,
    )
    published_asset_directory: PublishedAssetDirectoryRecord | None = None
    registration_fields_by_item: dict[int, FileRegistrationFields] = {}
    expected_file_identities_by_name: dict[str, MediaFileIdentity] = {}
    try:
        _update_operation_item(
            media_runtime_service,
            media_operation_id,
            first_import_item.plan_item_index,
            operation_item_stage="preparing",
            operation_item_intent={"asset_stage_identity": staged_asset_directory.stage_directory_identity.encode_directory_identity()},
        )
        stage_import_members(
            media_runtime_service,
            import_plan_snapshot.runtime_media_settings,
            media_operation_id,
            import_entry_snapshots,
            operation_control_state,
            staged_asset_directory,
            expected_file_identities_by_name,
            registration_fields_by_item,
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
            if media_operation_record.is_cancellation_requested or operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            retained_checkpoint_records = load_operation_checkpoint(
                database_write_transaction.database_write_session,
                media_operation_id,
                [selected_import_entry.plan_item_index for selected_import_entry in import_entry_snapshots],
            )
            created_asset_id = _register_imported_asset(
                database_write_transaction.database_write_session,
                media_runtime_service,
                media_operation_id,
                import_plan_snapshot,
                import_entry_snapshots,
                staged_asset_directory.media_asset_name,
                expected_file_identities_by_name,
                registration_fields_by_item,
            )
            del retained_checkpoint_records
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            if import_plan_snapshot.equipment_basis_snapshot is not None:
                database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
            # Item rows and Asset commit together. Materialize the receipt once at termination.
            update_media_operation(
                database_write_transaction.database_write_session,
                media_operation_id,
                {
                    "processed": media_operation_record.processed_item_count + len(import_entry_snapshots),
                    "target_asset_id": created_asset_id,
                },
            )
            database_write_transaction.write_receipt_reference = {
                "resource_id": created_asset_id,
                "operation_id": media_operation_id,
            }
    except BaseException as import_publication_error:
        if is_volume_full(import_publication_error) and published_asset_directory is None:
            retained_frames_by_index = {
                selected_import_entry.plan_item_index: PreparedImportFrameRecord(
                    StagedMediaFile(f"{asset_stage_key}/{selected_import_entry.publication_file_name}",
                                    expected_file_identities_by_name[selected_import_entry.publication_file_name]),
                    *registration_fields_by_item[selected_import_entry.plan_item_index],
                ) for selected_import_entry in import_entry_snapshots if selected_import_entry.plan_item_index in registration_fields_by_item
            }
            raise ImportVolumeFullError(retained_frames_by_index, staged_asset_directory) from import_publication_error
        if (
            not isinstance(import_publication_error, AstroPhotoError)
            or import_publication_error.application_error_code != ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            is_cleanup_pending = _rollback_import_asset_directory(
                media_runtime_service,
                media_operation_id,
                first_import_item.plan_item_index,
                staged_asset_directory,
                published_asset_directory,
                expected_file_identities_by_name,
            )
            if is_cleanup_pending:
                _mark_cleanup_pending(media_runtime_service, media_operation_id)
            elif is_volume_full(import_publication_error):
                raise ImportVolumeFullError({}, is_publication_reverted=True) from import_publication_error
        else:
            _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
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
    unit_failures_by_index: dict[int, tuple[Exception, OperationPhaseKind]],
    operation_stage_keys_by_unit: dict[int, str],
) -> None:
    """Stage, publish, and atomically register a bounded batch of image units.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        import_unit_entry_groups: Grouped entry lists consumed by one image batch.
        operation_control_state: Shared cancellation and stop state for worker execution.
        unit_failures_by_index: Known unit failures accumulated during a batch.
        operation_stage_keys_by_unit: Allocated stage keys indexed by unit.
    """
    planned_image_stages: list[tuple[str, _ImportEntrySnapshot]] = []
    for unit_member_entries in import_unit_entry_groups:
        if len(unit_member_entries) != 1:
            raise ValueError("Image batches require one file per unit")
        first_import_item = unit_member_entries[0]
        if first_import_item.target_asset_name is None:
            raise ValueError("Import plan has no Asset name")
        planned_image_stages.append((operation_stage_keys_by_unit[first_import_item.import_unit_index], first_import_item))
    staging_parent_directory = media_runtime_service.managed_media_paths.resolve_library_path(
        *OPERATION_STAGE_RELATIVE_PATH.parts, str(media_operation_id)
    )
    media_runtime_service.managed_media_paths.ensure_media_directory(staging_parent_directory)
    staged_image_units: list[_StagedImageUnitRecord] = []
    for operation_stage_key, first_import_item in planned_image_stages:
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
            if is_volume_full(raised_operation_error):
                break
            continue
        staged_image_units.append(_StagedImageUnitRecord([first_import_item], staged_asset_directory))
    if not staged_image_units:
        return

    def rollback_staged_image_units(uncommitted_image_units: list[_StagedImageUnitRecord]) -> None:
        """Roll back staged or rejected image units and persist cleanup-pending state.

        Args:
            uncommitted_image_units: Staged or published images whose registration did not commit.
        """
        is_cleanup_pending = False
        for rejected_image_unit in uncommitted_image_units:
            is_cleanup_pending |= _rollback_import_asset_directory(
                media_runtime_service,
                media_operation_id,
                rejected_image_unit.unit_member_entries[0].plan_item_index,
                rejected_image_unit.staged_asset_directory,
                rejected_image_unit.published_asset_directory,
                rejected_image_unit.expected_file_identities_by_name,
            )
        if is_cleanup_pending:
            try:
                _mark_cleanup_pending(media_runtime_service, media_operation_id)
            except Exception as raised_operation_error:
                raise _BatchRecoveryRequiredError(f"Cannot persist cleanup for import {media_operation_id}") from raised_operation_error

    if any(is_volume_full(unit_failure_error) for unit_failure_error, _ in unit_failures_by_index.values()):
        rollback_staged_image_units(staged_image_units)
        return

    try:
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            update_media_operation(
                database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "preparing"}
            )
            retained_checkpoint_records = load_operation_checkpoint(
                database_write_transaction.database_write_session,
                media_operation_id,
                [batch_image_unit.unit_member_entries[0].plan_item_index for batch_image_unit in staged_image_units],
            )
            for staged_image_unit in staged_image_units:
                first_import_item = staged_image_unit.unit_member_entries[0]
                _set_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    first_import_item.plan_item_index,
                    operation_item_stage="preparing",
                    operation_item_intent={
                        "asset_stage_identity": staged_image_unit.staged_asset_directory.stage_directory_identity.encode_directory_identity()
                    },
                )
    except BaseException as raised_operation_error:
        if (
            isinstance(raised_operation_error, AstroPhotoError)
            and raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
        else:
            rollback_staged_image_units(staged_image_units)
        raise

    prepared_image_units: list[_StagedImageUnitRecord] = []

    def prepare_independent_image(selected_image_unit: _StagedImageUnitRecord) -> None:
        """Write a single independent stage without sharing a database session.

        Args:
            selected_image_unit: One independent image with its own stage and registration data.
        """
        stage_import_members(
            media_runtime_service,
            import_plan_snapshot.runtime_media_settings,
            media_operation_id,
            selected_image_unit.unit_member_entries,
            operation_control_state,
            selected_image_unit.staged_asset_directory,
            selected_image_unit.expected_file_identities_by_name,
            selected_image_unit.registration_fields_by_item,
            should_persist_progress=False,
        )
        selected_image_unit.staged_asset_directory = replace(
            selected_image_unit.staged_asset_directory,
            staged_file_entries=tuple(selected_image_unit.expected_file_identities_by_name.items()),
        )

    stage_worker_count = _measure_conversion_slots(
        import_plan_snapshot.runtime_media_settings,
        [staged_image_unit.unit_member_entries[0] for staged_image_unit in staged_image_units],
    )
    for selected_image_unit, _, image_preparation_error in collect_staged_members(
        staged_image_units,
        prepare_independent_image,
        stage_worker_count,
        operation_control_state,
        should_stop_on_error=False,
    ):
        if image_preparation_error is not None:
            if isinstance(image_preparation_error, Exception) and not isinstance(image_preparation_error, _OperationCancelledError):
                unit_failures_by_index[selected_image_unit.unit_member_entries[0].import_unit_index] = (
                    image_preparation_error,
                    "preparing",
                )
            continue
        prepared_image_units.append(selected_image_unit)
        media_runtime_service.prepared_counts_by_operation[media_operation_id] = (
            media_runtime_service.prepared_counts_by_operation.get(media_operation_id, 0) + 1
        )
    if operation_control_state.is_stop_requested:
        rollback_staged_image_units(staged_image_units)
        raise _OperationCancelledError
    # A full disk stops dispatch. Release the empty private stages of undispatched images too.
    prepared_unit_indices = {prepared_image_unit.unit_member_entries[0].import_unit_index for prepared_image_unit in prepared_image_units}
    rollback_staged_image_units([image_stage_record for image_stage_record in staged_image_units
                                 if image_stage_record.unit_member_entries[0].import_unit_index not in prepared_unit_indices])
    prepared_image_units.sort(key=lambda prepared_image_unit: prepared_image_unit.unit_member_entries[0].plan_item_index)
    if not prepared_image_units:
        return
    try:
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            update_media_operation(
                database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "publishing"}
            )
            checkpoint_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
            if checkpoint_operation_record is None or checkpoint_operation_record.is_cancellation_requested:
                raise _OperationCancelledError
            retained_checkpoint_records = load_operation_checkpoint(
                database_write_transaction.database_write_session,
                media_operation_id,
                [batch_image_unit.unit_member_entries[0].plan_item_index for batch_image_unit in prepared_image_units],
            )
            for prepared_image_unit in prepared_image_units:
                first_import_item = prepared_image_unit.unit_member_entries[0]
                stored_file_name = first_import_item.publication_file_name
                _set_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    first_import_item.plan_item_index,
                    operation_item_stage="publishing",
                    operation_result_payload={
                        "fingerprint": prepared_image_unit.expected_file_identities_by_name[stored_file_name].encode_file_identity()
                    },
                )
        del retained_checkpoint_records
        asset_publication_parent = media_runtime_service.managed_media_paths.resolve_asset_parent(
            import_plan_snapshot.media_import_request.imported_media_type
        )
        media_runtime_service.managed_media_paths.ensure_media_directory(asset_publication_parent)
    except BaseException as raised_operation_error:
        if (
            isinstance(raised_operation_error, AstroPhotoError)
            and raised_operation_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
        ):
            _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
        else:
            rollback_staged_image_units(prepared_image_units)
        raise
    published_image_units: list[_StagedImageUnitRecord] = []
    for image_unit_index, prepared_image_unit in enumerate(prepared_image_units):
        if operation_control_state.is_stop_requested:
            rollback_staged_image_units(published_image_units + prepared_image_units[image_unit_index:])
            raise _OperationCancelledError
        try:
            prepared_image_unit.published_asset_directory = media_publication_service.publish_asset_stage(
                media_runtime_service.managed_media_paths,
                prepared_image_unit.staged_asset_directory,
                prepared_image_unit.expected_file_identities_by_name,
                is_parent_ready=True,
            )
        except Exception as raised_operation_error:
            rollback_staged_image_units([prepared_image_unit])
            unit_failures_by_index[prepared_image_unit.unit_member_entries[0].import_unit_index] = (raised_operation_error, "publishing")
            continue
        published_image_units.append(prepared_image_unit)
    if not published_image_units:
        return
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
            last_registered_asset_id: int | None = None
            registered_checkpoint_records = load_operation_checkpoint(
                database_write_transaction.database_write_session,
                media_operation_id,
                [batch_image_unit.unit_member_entries[0].plan_item_index for batch_image_unit in published_image_units],
            )
            for published_image_unit in published_image_units:
                try:
                    with database_write_transaction.database_write_session.begin_nested() if is_savepoint_isolated else nullcontext():
                        created_asset_id = _register_imported_asset(
                            database_write_transaction.database_write_session,
                            media_runtime_service,
                            media_operation_id,
                            import_plan_snapshot,
                            published_image_unit.unit_member_entries,
                            published_image_unit.staged_asset_directory.media_asset_name,
                            published_image_unit.expected_file_identities_by_name,
                            published_image_unit.registration_fields_by_item,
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
                    rejected_image_units.append(published_image_unit)
                    unit_failures_by_index[published_image_unit.unit_member_entries[0].import_unit_index] = (
                        raised_operation_error,
                        "publishing",
                    )
                    continue
                processed_item_count += 1
                last_registered_asset_id = created_asset_id
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            del registered_checkpoint_records
            if last_registered_asset_id is not None:
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY_IMAGES)
                if import_plan_snapshot.equipment_basis_snapshot is not None:
                    database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
                update_media_operation(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    {"processed": processed_item_count, "target_asset_id": last_registered_asset_id},
                )
                database_write_transaction.write_receipt_reference = {
                    "resource_id": last_registered_asset_id,
                    "operation_id": media_operation_id,
                }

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
            _mark_commit_unconfirmed(media_runtime_service, media_operation_id)
        else:
            rollback_staged_image_units(published_image_units)
        raise
    rollback_staged_image_units(rejected_image_units)


def _rollback_import_asset_directory(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    operation_item_index: int,
    staged_asset_directory: StagedAssetDirectoryRecord,
    published_asset_directory: PublishedAssetDirectoryRecord | None,
    expected_file_identities_by_name: dict[str, MediaFileIdentity],
) -> bool:
    """Remove an unpublished or rejected directory and report whether cleanup remains pending.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        operation_item_index: Zero-based index of one operation item.
        staged_asset_directory: Private operation-owned directory receiving staged files.
        published_asset_directory: Published directory record being removed or verified.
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
                published_asset_directory.asset_media_type,
                published_asset_directory.media_asset_name,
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
