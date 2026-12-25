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
from ....storage.media import publication as media_publication_service
from ....storage.media import reading as media_reading_service
from ..decoding import MediaProbeFactsRecord
from ..imports.models import _ImportEntrySnapshot, _ImportPlanSnapshot
from ..imports.sources import _load_library_checks, _verify_library_source
from ..operations import _mark_cleanup_pending, _OperationCancelledError, _set_operation_item, _update_operation_state
from ..recovery.imports import delete_append_stage_file
from ..runner import MediaOperationControlState
from ..runtime import MediaLibraryService
from .prepare import ConversionRequestCallback, prepare_import_file


def _append_sequence_unit(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    import_plan_snapshot: _ImportPlanSnapshot,
    import_entry_snapshots: list[_ImportEntrySnapshot],
    operation_control_state: MediaOperationControlState,
    take_conversion_callback: ConversionRequestCallback,
) -> dict[str, object]:
    """Stage, verify, and publish every frame appended to an existing sequence.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        import_entry_snapshots: Planned entries handled by this unit or checkpoint.
        operation_control_state: Shared cancellation and stop state for worker execution.
        take_conversion_callback: Callback returning a prefetched converted payload.
    """
    if (
        import_plan_snapshot.append_target_id is None
        or import_plan_snapshot.append_target_version is None
        or import_plan_snapshot.append_before_count is None
    ):
        raise ValueError("Append plan has no target snapshot")
    first_import_item = import_entry_snapshots[0]
    if first_import_item.target_asset_name is None:
        raise ValueError("Append plan has no target name")
    checkpoint_file_count = media_runtime_service.media_runtime_settings.import_checkpoint_files
    staged_file_rows: list[tuple[_ImportEntrySnapshot, StagedMediaFile, MediaProbeFactsRecord, dict[str, object]]] = []
    published_file_rows: list[tuple[_ImportEntrySnapshot, PublishedMediaFile, MediaProbeFactsRecord, dict[str, object]]] = []
    try:
        for import_entry_batch in batched(import_entry_snapshots, checkpoint_file_count):
            if operation_control_state.is_stop_requested:
                raise _OperationCancelledError
            library_source_checks_by_item = _load_library_checks(media_runtime_service, import_entry_batch)
            allocated_stage_keys = [
                media_runtime_service.managed_media_paths.allocate_operation_stage_key(
                    media_operation_id, import_entry_snapshot.plan_item_index
                )
                for import_entry_snapshot in import_entry_batch
            ]
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                if import_entry_batch[0] is first_import_item:
                    update_media_operation(
                        database_write_transaction.database_write_session, media_operation_id, {"status": "running", "phase": "preparing"}
                    )
                for import_entry_snapshot, operation_stage_key in zip(import_entry_batch, allocated_stage_keys, strict=True):
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        import_entry_snapshot.plan_item_index,
                        operation_item_stage="staging",
                        operation_item_intent={"stage_key": operation_stage_key},
                    )
            for import_entry_snapshot, operation_stage_key in zip(import_entry_batch, allocated_stage_keys, strict=True):
                if operation_control_state.is_stop_requested:
                    raise _OperationCancelledError
                if import_entry_snapshot.source_asset_id is not None:
                    _verify_library_source(media_runtime_service, import_entry_snapshot, library_source_checks_by_item)
                staged_media_file, managed_media_facts, conversion_metadata_record = prepare_import_file(
                    media_runtime_service,
                    import_entry_snapshot,
                    operation_stage_key,
                    take_conversion_callback,
                    operation_control_state,
                )
                staged_file_rows.append((import_entry_snapshot, staged_media_file, managed_media_facts, conversion_metadata_record))

            # A rename can finish before the next checkpoint. Persist both names and the identity first.
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                for import_entry_snapshot, staged_media_file, _, _ in staged_file_rows[-len(import_entry_batch) :]:
                    target_asset_path = media_runtime_service.managed_media_paths.build_asset_relative_key(
                        "sequence",
                        first_import_item.target_asset_name,
                        import_entry_snapshot.stored_file_name or import_entry_snapshot.source_file_name,
                    )
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        import_entry_snapshot.plan_item_index,
                        operation_item_stage="staged",
                        operation_result_payload={
                            "relative_key": target_asset_path,
                            "fingerprint": staged_media_file.staged_file_fingerprint,
                        },
                    )
                if import_entry_batch[-1] is import_entry_snapshots[-1]:
                    update_media_operation(database_write_transaction.database_write_session, media_operation_id, {"phase": "publishing"})

        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError
        _verify_append_target(media_runtime_service, import_plan_snapshot)
        for staged_file_batch in batched(staged_file_rows, checkpoint_file_count):
            for import_entry_snapshot, staged_media_file, managed_media_facts, conversion_metadata_record in staged_file_batch:
                if operation_control_state.is_stop_requested:
                    raise _OperationCancelledError
                published_media_file = media_publication_service.publish_staged_file(
                    media_runtime_service.managed_media_paths,
                    staged_media_file,
                    asset_media_type="sequence",
                    media_asset_name=first_import_item.target_asset_name,
                    stored_media_filename=import_entry_snapshot.stored_file_name or import_entry_snapshot.source_file_name,
                )
                published_file_rows.append((import_entry_snapshot, published_media_file, managed_media_facts, conversion_metadata_record))
            with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
                for import_entry_snapshot, published_media_file, _, _ in published_file_rows[-len(staged_file_batch) :]:
                    _set_operation_item(
                        database_write_transaction.database_write_session,
                        media_operation_id,
                        import_entry_snapshot.plan_item_index,
                        operation_item_stage="published",
                        operation_result_payload={"relative_key": published_media_file.published_relative_key},
                    )
                if len(published_file_rows) == len(import_entry_snapshots):
                    update_media_operation(database_write_transaction.database_write_session, media_operation_id, {"phase": "committing"})

        _verify_append_directory(media_runtime_service, import_plan_snapshot, published_file_rows)
        if operation_control_state.is_stop_requested:
            raise _OperationCancelledError
        with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
            media_asset_record = get_asset_record(database_write_transaction.database_write_session, import_plan_snapshot.append_target_id)
            current_file_count = (
                database_write_transaction.database_write_session.scalar(
                    select(func.count())
                    .select_from(ManagedFileRecord)
                    .where(ManagedFileRecord.media_asset_id == import_plan_snapshot.append_target_id)
                )
                or 0
            )
            if (
                media_asset_record is None
                or media_asset_record.asset_media_type != "sequence"
                or media_asset_record.asset_row_version != import_plan_snapshot.append_target_version
                or current_file_count != import_plan_snapshot.append_before_count
            ):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            asset_provenance_inputs: list[AssetSourceInput] = []
            for published_file_row in published_file_rows:
                import_entry_snapshot = published_file_row[0]
                if (
                    import_entry_snapshot.source_asset_id is None
                    or import_entry_snapshot.source_file_id is None
                    or import_entry_snapshot.source_row_version is None
                ):
                    continue
                source_asset_record = get_asset_record(
                    database_write_transaction.database_write_session, import_entry_snapshot.source_asset_id
                )
                source_file_record = get_asset_file(
                    database_write_transaction.database_write_session,
                    import_entry_snapshot.source_asset_id,
                    import_entry_snapshot.source_file_id,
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
            media_asset_record.asset_row_version += 1
            last_file_position = database_write_transaction.database_write_session.scalar(
                select(func.max(ManagedFileRecord.managed_file_position)).where(
                    ManagedFileRecord.media_asset_id == media_asset_record.media_asset_id
                )
            )
            for item_position_index, (
                import_entry_snapshot,
                published_media_file,
                managed_media_facts,
                conversion_metadata_record,
            ) in enumerate(published_file_rows, start=last_file_position + 1):
                database_write_transaction.database_write_session.add(
                    ManagedFileRecord(
                        media_asset_id=media_asset_record.media_asset_id,
                        managed_file_position=item_position_index,
                        managed_file_original_filename=import_entry_snapshot.source_file_name,
                        managed_file_stored_filename=published_media_file.stored_media_filename,
                        stored_name_key=published_media_file.stored_media_filename.casefold(),
                        managed_file_format=managed_media_facts.media_file_format,
                        managed_file_size_bytes=published_media_file.published_size_bytes,
                        image_width_pixels=managed_media_facts.image_width_pixels,
                        image_height_pixels=managed_media_facts.image_height_pixels,
                        image_channel_count=managed_media_facts.image_channel_count,
                        managed_file_pixel_representation=managed_media_facts.pixel_value_representation,
                        managed_file_bit_depth=managed_media_facts.sample_bit_depth,
                        managed_file_sample_type=managed_media_facts.sample_data_type,
                        managed_file_registered_fingerprint=published_media_file.published_file_fingerprint,
                        managed_file_media_properties=managed_media_facts.media_format_properties,
                        managed_file_conversion=conversion_metadata_record,
                    )
                )
            database_write_transaction.database_write_session.flush()
            append_asset_sources(
                database_write_transaction.database_write_session, media_asset_record.media_asset_id, asset_provenance_inputs
            )
            media_operation_record = get_media_operation(database_write_transaction.database_write_session, media_operation_id)
            if media_operation_record is None:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            media_operation_receipt = dict(media_operation_record.media_operation_receipt or {})
            append_receipt_result = {
                "asset_id": media_asset_record.media_asset_id,
                "added_count": len(published_file_rows),
                "file_count": import_plan_snapshot.append_before_count + len(published_file_rows),
                "row_version": media_asset_record.asset_row_version,
            }
            media_operation_receipt.update({"append": True, "append_result": append_receipt_result})
            for item_position_index, published_file_row in enumerate(published_file_rows):
                import_entry_snapshot = published_file_row[0]
                published_media_file = published_file_row[1]
                update_media_operation_item(
                    database_write_transaction.database_write_session,
                    media_operation_id,
                    import_entry_snapshot.plan_item_index,
                    {
                        "asset_id": media_asset_record.media_asset_id,
                        "stage": "committed",
                        "error": None,
                        "result": {**append_receipt_result, "relative_key": published_media_file.published_relative_key}
                        if item_position_index == 0
                        else {"relative_key": published_media_file.published_relative_key},
                    },
                )
            update_media_operation(
                database_write_transaction.database_write_session,
                media_operation_id,
                {
                    "processed": media_operation_record.processed_item_count + len(published_file_rows),
                    "receipt": media_operation_receipt,
                    "target_asset_id": media_asset_record.media_asset_id,
                },
            )
            database_write_transaction.write_receipt_reference = {
                "resource_id": media_asset_record.media_asset_id,
                "operation_id": media_operation_id,
            }
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        return append_receipt_result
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
            raise
        is_cleanup_pending = False
        for import_entry_snapshot, staged_media_file, _, _ in reversed(staged_file_rows):
            try:
                target_asset_path = media_runtime_service.managed_media_paths.build_asset_relative_key(
                    "sequence",
                    first_import_item.target_asset_name,
                    import_entry_snapshot.stored_file_name or import_entry_snapshot.source_file_name,
                )
                delete_append_stage_file(media_runtime_service, media_operation_id, staged_media_file, target_asset_path)
            except Exception:
                is_cleanup_pending = True
        if is_cleanup_pending:
            _mark_cleanup_pending(media_runtime_service, media_operation_id)
        raise


def _verify_append_target(media_runtime_service: MediaLibraryService, import_plan_snapshot: _ImportPlanSnapshot) -> None:
    """Confirm the target sequence revision and physical manifest still match the preview.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
    """
    if (
        import_plan_snapshot.append_target_id is None
        or import_plan_snapshot.append_target_version is None
        or import_plan_snapshot.append_before_count is None
    ):
        raise ValueError("Append target snapshot is incomplete")
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_asset_record = get_asset_record(database_read_session, import_plan_snapshot.append_target_id)
        item_record_count = (
            database_read_session.scalar(
                select(func.count())
                .select_from(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == import_plan_snapshot.append_target_id)
            )
            or 0
        )
        if (
            media_asset_record is None
            or media_asset_record.asset_media_type != "sequence"
            or media_asset_record.asset_row_version != import_plan_snapshot.append_target_version
            or item_record_count != import_plan_snapshot.append_before_count
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    actual_managed_manifest = dict(
        media_reading_service.list_asset_entries(
            media_runtime_service.managed_media_paths,
            "sequence",
            import_plan_snapshot.import_entry_snapshots[0].target_asset_name or "",
        )
    )
    if actual_managed_manifest != dict(import_plan_snapshot.target_append_manifest):
        raise AstroPhotoError(
            ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_files_changed"}
        )


def _verify_append_directory(
    media_runtime_service: MediaLibraryService,
    import_plan_snapshot: _ImportPlanSnapshot,
    published_file_rows: list[tuple[_ImportEntrySnapshot, PublishedMediaFile, MediaProbeFactsRecord, dict[str, object]]],
) -> None:
    """Confirm the published sequence directory matches the expected verified manifest.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        import_plan_snapshot: Immutable import plan snapshot used by the operation.
        published_file_rows: Published file records paired with their entry and conversion data.
    """
    expected_file_identity = dict(import_plan_snapshot.target_append_manifest)
    expected_file_identity.update(
        {
            published_media_file.stored_media_filename: MediaFileIdentity.decode_file_identity(
                published_media_file.published_file_fingerprint
            )
            for published_entry_snapshot, published_media_file, _managed_media_facts, _managed_conversion_metadata in published_file_rows
        }
    )
    actual_managed_manifest = dict(
        media_reading_service.list_asset_entries(
            media_runtime_service.managed_media_paths,
            "sequence",
            import_plan_snapshot.import_entry_snapshots[0].target_asset_name or "",
        )
    )
    if actual_managed_manifest != expected_file_identity:
        raise AstroPhotoError(
            ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "managed_files_changed"}
        )
