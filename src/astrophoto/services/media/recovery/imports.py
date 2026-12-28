"""Reconcile interrupted imports against persisted checkpoints and file identities."""

from __future__ import annotations

from itertools import batched

from sqlalchemy import select

from ....database.models.assets import ManagedFileRecord
from ....database.repositories.assets.queries import is_asset_name_registered
from ....database.repositories.media_operations import (
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ....domain.assets import ASSET_MEDIA_TYPES
from ....domain.equipment import normalize_search_name_key
from ....domain.operations import OperationStatusKind
from ....storage.media import MediaDirectoryIdentity, MediaFileIdentity, StagedMediaFile
from ....storage.media import deletions as media_deletion_storage
from ....storage.media import publication as media_publication_storage
from ....storage.media import reading as media_file_reading
from ....storage.media import staging as media_file_staging
from ..operations import _update_operation_item
from ..runtime import MediaLibraryService
from .snapshots import _find_directory_stage_key, _load_operation_item_snapshots, _OperationItemSnapshot


def _recover_import_operation(media_runtime_service: MediaLibraryService, media_operation_id: int) -> None:
    """Reconcile an interrupted import or append without resuming external sources.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Interrupted import operation to reconcile.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = get_media_operation(database_read_session, media_operation_id)
        if media_operation_record is None or media_operation_record.media_operation_kind != "import":
            return
        operation_item_snapshots = _load_operation_item_snapshots(media_runtime_service, database_read_session, media_operation_id)
        saved_import_receipt = media_operation_record.media_operation_receipt or {}
        is_queued_continuation = media_operation_record.media_operation_status == "queued" and bool(saved_import_receipt.get("pause"))
        is_sequence_append = bool(saved_import_receipt.get("append"))
        append_operation_result = saved_import_receipt.get("append_result")
        is_append_committed = isinstance(append_operation_result, dict) and isinstance(append_operation_result.get("added_count"), int)
        registered_filename_keys: set[str] = set()
        if is_sequence_append and not is_append_committed:
            if media_operation_record.target_asset_id is None or any(
                item_recovery_snapshot.media_asset_id is not None for item_recovery_snapshot in operation_item_snapshots
            ):
                raise ValueError("Inconsistent append registration")
            candidate_name_keys = {
                candidate_stored_filename.casefold()
                for item_recovery_snapshot in operation_item_snapshots
                if isinstance(candidate_stored_filename := (item_recovery_snapshot.operation_item_intent or {}).get("stored_filename"), str)
            }
            for candidate_filename_batch in batched(
                candidate_name_keys, media_runtime_service.media_runtime_settings.import_checkpoint_files
            ):
                registered_filename_keys.update(
                    database_read_session.scalars(
                        select(ManagedFileRecord.stored_name_key).where(
                            ManagedFileRecord.media_asset_id == media_operation_record.target_asset_id,
                            ManagedFileRecord.stored_name_key.in_(candidate_filename_batch),
                        )
                    )
                )

    if is_queued_continuation:
        from ..imports.pause import restore_queued_continuation

        restore_queued_continuation(media_runtime_service, media_operation_id)
        return
    compensated_item_indices: list[int] = []
    if is_sequence_append:
        if is_append_committed:
            recovered_operation_status: OperationStatusKind = "completed"
        else:
            append_location_id = operation_item_snapshots[0].operation_item_intent["storage_location_id"]
            _recover_append_files(media_runtime_service.bind_media_location(append_location_id), media_operation_id, registered_filename_keys, operation_item_snapshots)
            recovered_operation_status = "blocked"
    else:
        created_unit_indices: set[int] = set()
        has_recorded_failure = False
        operation_items_by_unit: dict[int, list[_OperationItemSnapshot]] = {}
        for item_recovery_snapshot in operation_item_snapshots:
            operation_items_by_unit.setdefault(item_recovery_snapshot.operation_unit_index, []).append(item_recovery_snapshot)
            if item_recovery_snapshot.operation_item_stage == "committed" and item_recovery_snapshot.media_asset_id is not None:
                created_unit_indices.add(item_recovery_snapshot.operation_unit_index)
            if item_recovery_snapshot.operation_error_payload:
                has_recorded_failure = True
        for operation_unit_index, operation_unit_items in operation_items_by_unit.items():
            if operation_unit_index in created_unit_indices:
                continue
            if any(item_recovery_snapshot.media_asset_id is not None for item_recovery_snapshot in operation_unit_items):
                raise ValueError("Uncommitted import unit already has registered asset IDs")
            import_location_id = operation_unit_items[0].operation_item_intent["storage_location_id"]
            _recover_import_unit(media_runtime_service.bind_media_location(import_location_id), media_operation_id, operation_unit_items)
            compensated_item_indices.extend(
                item_recovery_snapshot.operation_item_index
                for item_recovery_snapshot in operation_unit_items
                if item_recovery_snapshot.operation_result_payload and not item_recovery_snapshot.operation_error_payload
            )
        if created_unit_indices and len(created_unit_indices) == len(operation_items_by_unit) and not has_recorded_failure:
            recovered_operation_status = "completed"
        elif created_unit_indices:
            recovered_operation_status = "partial"
        elif has_recorded_failure:
            recovered_operation_status = "failed"
        else:
            recovered_operation_status = "blocked"

    operation_error_payload = (
        None
        if recovered_operation_status == "completed"
        else {
            "code": "operation_requires_source_reselection",
            "stage": "startup_recovery",
            "reason_code": "external_source_not_resumed",
            "request_id": None,
        }
    )
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        # Clear only compensated checkpoints. A fingerprint alone is not a committed result.
        for operation_item_index in compensated_item_indices:
            update_media_operation_item(
                database_write_transaction.database_write_session, media_operation_id, operation_item_index, {"result": None}
            )
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {"status": recovered_operation_status, "phase": "finished", "cleanup_pending": False, "error": operation_error_payload},
        )


def _recover_import_unit(
    media_runtime_service: MediaLibraryService, media_operation_id: int, unit_item_snapshots: list[_OperationItemSnapshot]
) -> None:
    """Restore or remove durable stages left by one uncommitted import unit.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        media_operation_id: Interrupted import operation that owns discovered stages.
        unit_item_snapshots: Detached checkpoints for every item in the unit.

    Raises:
        ValueError: If a stage cannot be safely attributed to the current asset state.
    """
    first_operation_item = unit_item_snapshots[0]
    first_item_intent = first_operation_item.operation_item_intent or {}
    media_asset_name = first_item_intent.get("asset_name")
    asset_media_type = first_item_intent.get("media_type")
    if not isinstance(media_asset_name, str) or asset_media_type not in ASSET_MEDIA_TYPES:
        raise ValueError("Interrupted import unit has no safe Asset target")

    expected_identities_by_name: dict[str, MediaFileIdentity] = {}
    for item_recovery_snapshot in unit_item_snapshots:
        operation_item_intent = item_recovery_snapshot.operation_item_intent or {}
        operation_result_payload = item_recovery_snapshot.operation_result_payload or {}
        stored_media_filename = operation_item_intent.get("stored_filename")
        staged_file_fingerprint = operation_result_payload.get("fingerprint")
        if isinstance(stored_media_filename, str) and isinstance(staged_file_fingerprint, dict):
            expected_identities_by_name[stored_media_filename] = MediaFileIdentity.decode_file_identity(staged_file_fingerprint)

    asset_stage_key = first_item_intent.get("asset_stage_key")
    encoded_directory_identity = first_item_intent.get("asset_stage_identity")
    staged_directory_identity = (
        MediaDirectoryIdentity.decode_directory_identity(encoded_directory_identity)
        if isinstance(encoded_directory_identity, dict)
        else None
    )
    has_unpublished_stage = isinstance(asset_stage_key, str) and media_deletion_storage.has_asset_directory_stage(
        media_runtime_service.managed_media_paths, asset_stage_key
    )
    if has_unpublished_stage:
        media_publication_storage.remove_interrupted_asset_stage(
            media_runtime_service.managed_media_paths,
            asset_stage_key,
            expected_identities_by_name,
            expected_directory_identity=staged_directory_identity,
        )

    cleanup_stage_key = _find_directory_stage_key(unit_item_snapshots, "cleanup_stage_key")
    # The first publication creates the category directory. A unit still in its
    # private stage, or interrupted before recording any files, has no target to scan.
    if cleanup_stage_key is None and (
        has_unpublished_stage or (first_operation_item.operation_item_stage in ("queued", "preparing") and not expected_identities_by_name)
    ):
        return
    if cleanup_stage_key is not None and media_deletion_storage.has_asset_directory_stage(
        media_runtime_service.managed_media_paths, cleanup_stage_key
    ):
        if staged_directory_identity is None or len(expected_identities_by_name) != len(unit_item_snapshots):
            raise ValueError("Import cleanup stage has no complete manifest")
        media_deletion_storage.recover_asset_removal(
            media_runtime_service.managed_media_paths,
            cleanup_stage_key,
            asset_media_type,
            media_asset_name,
            expected_identities_by_name,
            expected_directory_identity=staged_directory_identity,
            should_restore_directory=False,
        )

    # A published directory may exist even when the worker crashed before it
    # persisted the `published` item stage. It is removable only when both the
    # complete file manifest and the operation-owned directory identity match.
    asset_file_entries = media_file_reading.inspect_asset_entries(
        media_runtime_service.managed_media_paths, asset_media_type, media_asset_name
    )
    if asset_file_entries is not None:
        if len(expected_identities_by_name) != len(unit_item_snapshots) or staged_directory_identity is None:
            raise ValueError("Published uncommitted import has no complete manifest")
        observed_identities_by_name = dict(asset_file_entries)
        if observed_identities_by_name != expected_identities_by_name:
            raise ValueError("Published uncommitted import changed before recovery")
        with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
            is_directory_registered = is_asset_name_registered(
                database_read_session, asset_media_type, normalize_search_name_key(media_asset_name)
            )
        if is_directory_registered:
            raise ValueError("Uncommitted import directory now belongs to a registered Asset")
        cleanup_stage_key = cleanup_stage_key or media_runtime_service.managed_media_paths.allocate_removal_stage_key(media_operation_id)
        _update_operation_item(
            media_runtime_service,
            media_operation_id,
            first_operation_item.operation_item_index,
            operation_item_stage="recovering",
            operation_item_intent={"cleanup_stage_key": cleanup_stage_key},
        )
        if not media_deletion_storage.has_asset_directory_stage(media_runtime_service.managed_media_paths, cleanup_stage_key):
            media_deletion_storage.stage_asset_removal(
                media_runtime_service.managed_media_paths,
                asset_media_type,
                media_asset_name,
                media_operation_id,
                expected_identities_by_name,
                requested_stage_key=cleanup_stage_key,
                expected_directory_identity=staged_directory_identity,
            )
        media_deletion_storage.recover_asset_removal(
            media_runtime_service.managed_media_paths,
            cleanup_stage_key,
            asset_media_type,
            media_asset_name,
            expected_identities_by_name,
            expected_directory_identity=staged_directory_identity,
            should_restore_directory=False,
        )


def _delete_import_stage_file(media_runtime_service: MediaLibraryService, item_recovery_snapshot: _OperationItemSnapshot) -> None:
    """Remove one owned import stage file using its persisted fingerprint.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        item_recovery_snapshot: Import item whose stage is reconciled.

    Raises:
        ValueError: If an existing stage has no persisted identity.
    """
    operation_item_intent = item_recovery_snapshot.operation_item_intent or {}
    operation_stage_key = operation_item_intent.get("stage_key")
    if not isinstance(operation_stage_key, str) or not media_deletion_storage.has_staged_file(
        media_runtime_service.managed_media_paths, operation_stage_key
    ):
        return
    staged_file_fingerprint = (item_recovery_snapshot.operation_result_payload or {}).get("fingerprint")
    if isinstance(staged_file_fingerprint, dict):
        staged_file_identity = MediaFileIdentity.decode_file_identity(staged_file_fingerprint)
        media_file_staging.remove_staged_file(
            media_runtime_service.managed_media_paths,
            StagedMediaFile(operation_stage_key, staged_file_identity),
        )
    else:
        raise ValueError("Interrupted upload has no persisted file identity")


def _recover_append_files(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    registered_filename_keys: set[str],
    append_item_snapshots: list[_OperationItemSnapshot],
) -> None:
    """Remove safely identified uncommitted files from an interrupted append.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        media_operation_id: Interrupted append operation.
        registered_filename_keys: Case-folded filenames already registered on the target asset.
        append_item_snapshots: Detached checkpoints for the appended frames.

    Raises:
        Exception: The first conflict that prevents safely attributing a staged file.
    """
    first_recovery_error = None
    for append_item_snapshot in append_item_snapshots:
        operation_item_intent = append_item_snapshot.operation_item_intent or {}
        operation_result_payload = append_item_snapshot.operation_result_payload or {}
        operation_stage_key = operation_item_intent.get("stage_key")
        target_relative_key = operation_result_payload.get("relative_key")
        staged_file_fingerprint = operation_result_payload.get("fingerprint")
        media_asset_name = operation_item_intent.get("asset_name")
        stored_media_filename = operation_item_intent.get("stored_filename")
        try:
            if not isinstance(staged_file_fingerprint, dict):
                if target_relative_key is not None:
                    raise ValueError("Append target has no persisted identity")
                _delete_import_stage_file(media_runtime_service, append_item_snapshot)
                continue
            if (
                not isinstance(operation_stage_key, str)
                or not isinstance(media_asset_name, str)
                or not isinstance(stored_media_filename, str)
                or stored_media_filename.casefold() in registered_filename_keys
                or target_relative_key
                != media_runtime_service.managed_media_paths.build_asset_relative_key("sequence", media_asset_name, stored_media_filename)
            ):
                raise ValueError("Append target is unknown or already registered")
            staged_file_identity = MediaFileIdentity.decode_file_identity(staged_file_fingerprint)
            delete_append_stage_file(
                media_runtime_service,
                media_operation_id,
                StagedMediaFile(operation_stage_key, staged_file_identity),
                target_relative_key,
            )
        except (OSError, ValueError, TypeError) as caught_operation_failure:
            # A replacement protects that file, but does not invalidate other frames' evidence.
            first_recovery_error = first_recovery_error or caught_operation_failure
    if first_recovery_error is not None:
        raise first_recovery_error


def delete_append_stage_file(
    media_runtime_service: MediaLibraryService, media_operation_id: int, staged_media_record: StagedMediaFile, target_relative_key: str
) -> None:
    """Reuse the recorded stage name so rollback itself is restartable without another checkpoint.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        media_operation_id: Append operation that owns the staged file.
        staged_media_record: Persisted stage and fingerprint for the appended file.
        target_relative_key: Library-relative destination of the unregistered frame.
    """
    if not media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, staged_media_record.storage_relative_key):
        try:
            media_deletion_storage.stage_file_deletion(
                media_runtime_service.managed_media_paths,
                target_relative_key,
                media_operation_id,
                staged_media_record.staged_file_identity,
                requested_stage_key=staged_media_record.storage_relative_key,
            )
        except FileNotFoundError:
            return
    media_file_staging.remove_staged_file(media_runtime_service.managed_media_paths, staged_media_record)
