"""Recovery imports for managed media."""

from __future__ import annotations

from sqlalchemy import select

from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.repositories.media_operations import (
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ....domain.equipment import normalize_search_name_key
from ....domain.operations import OperationStatusKind
from ....storage.media import MediaDirectoryIdentity, MediaFileIdentity, StagedMediaFile
from ....storage.media import deletions as media_deletion_storage
from ....storage.media import publication as media_publication_storage
from ....storage.media import reading as media_file_reading
from ....storage.media import staging as media_file_staging
from ..operations import _list_all_operation_items, _update_operation_item
from ..recovery.snapshots import _OperationItemSnapshot, _read_operation_item_snapshot
from ..runtime import MediaLibraryService


def _recover_import_operation(media_runtime_service: MediaLibraryService, media_operation_id: int) -> None:
    """Reconcile an interrupted import or append without resuming external sources.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Interrupted import operation to reconcile.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        media_operation_record = get_media_operation(database_access_session, media_operation_id)
        if media_operation_record is None or media_operation_record.media_operation_kind != "import":
            return
        operation_item_records = [
            _read_operation_item_snapshot(operation_item_record)
            for operation_item_record in _list_all_operation_items(media_runtime_service, database_access_session, media_operation_id)
        ]
        operation_receipt_record = dict(media_operation_record.media_operation_receipt or {})
        append_operation_result = operation_receipt_record.get("append_result")
        is_append_committed = isinstance(append_operation_result, dict) and isinstance(append_operation_result.get("added_count"), int)
        registered_storage_names: set[str] = set()
        if operation_receipt_record.get("append") and not is_append_committed:
            if media_operation_record.target_asset_id is None or any(
                operation_item_record.media_asset_id is not None for operation_item_record in operation_item_records
            ):
                raise ValueError("Inconsistent append registration")
            registered_storage_names = set(
                database_access_session.scalars(
                    select(ManagedFileRecord.stored_name_key).where(
                        ManagedFileRecord.media_asset_id == media_operation_record.target_asset_id
                    )
                )
            )

    recovered_item_indices: list[int] = []
    if bool(operation_receipt_record.get("append")):
        if is_append_committed:
            operation_status_value: OperationStatusKind = "completed"
        else:
            _recover_append_files(media_runtime_service, media_operation_id, registered_storage_names, operation_item_records)
            operation_status_value = "blocked"
    else:
        created_unit_indices = {
            operation_item_record.operation_unit_index
            for operation_item_record in operation_item_records
            if operation_item_record.operation_item_stage == "committed" and operation_item_record.media_asset_id is not None
        }
        operation_items_by_unit: dict[int, list[_OperationItemSnapshot]] = {}
        for operation_item_record in operation_item_records:
            operation_items_by_unit.setdefault(operation_item_record.operation_unit_index, []).append(operation_item_record)
        for operation_unit_index, operation_unit_items in operation_items_by_unit.items():
            if operation_unit_index in created_unit_indices:
                continue
            if any(operation_item_record.media_asset_id is not None for operation_item_record in operation_unit_items):
                raise ValueError("Uncommitted import unit already has registered asset IDs")
            _recover_import_unit(media_runtime_service, media_operation_id, operation_unit_items)
            recovered_item_indices.extend(
                operation_item_record.operation_item_index
                for operation_item_record in operation_unit_items
                if operation_item_record.operation_result_payload and not operation_item_record.operation_error_payload
            )
        created_unit_count = len(created_unit_indices)
        failed_unit_count = len(
            {
                operation_item_record.operation_unit_index
                for operation_item_record in operation_item_records
                if operation_item_record.operation_error_payload
            }
        )
        if created_unit_count and created_unit_count == len(operation_items_by_unit) and not failed_unit_count:
            operation_status_value = "completed"
        elif created_unit_count:
            operation_status_value = "partial"
        elif failed_unit_count:
            operation_status_value = "failed"
        else:
            operation_status_value = "blocked"

    operation_error_payload = (
        None
        if operation_status_value == "completed"
        else {
            "code": "operation_requires_source_reselection",
            "stage": "startup_recovery",
            "reason_code": "external_source_not_resumed",
            "request_id": None,
        }
    )
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        # Clear only compensated checkpoints. A fingerprint alone is not a committed result.
        for operation_item_index in recovered_item_indices:
            update_media_operation_item(
                database_write_transaction.database_write_session, media_operation_id, operation_item_index, {"result": None}
            )
        update_media_operation(
            database_write_transaction.database_write_session,
            media_operation_id,
            {"status": operation_status_value, "phase": "finished", "cleanup_pending": False, "error": operation_error_payload},
        )


def _recover_import_unit(
    media_runtime_service: MediaLibraryService, media_operation_id: int, operation_item_records: list[_OperationItemSnapshot]
) -> None:
    """Restore or remove durable stages left by one uncommitted import unit.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        media_operation_id: Interrupted import operation that owns discovered stages.
        operation_item_records: Snapshots for every item in the unit.

    Raises:
        ValueError: If a stage cannot be safely attributed to the current asset state.
    """
    if not operation_item_records:
        return
    first_operation_item = operation_item_records[0]
    operation_item_intent = first_operation_item.operation_item_intent or {}
    media_asset_name = operation_item_intent.get("asset_name")
    asset_media_type = operation_item_intent.get("media_type")
    if not isinstance(media_asset_name, str) or asset_media_type not in ("image", "sequence", "video"):
        raise ValueError("Interrupted import unit has no safe Asset target")

    expected_file_identity_mapping: dict[str, MediaFileIdentity] = {}
    persisted_manifest_fields = operation_item_intent.get("expected_entries")
    if isinstance(persisted_manifest_fields, dict):
        expected_file_identity_mapping = {
            str(manifest_stored_filename): MediaFileIdentity.decode_file_identity(manifest_file_identity)
            for manifest_stored_filename, manifest_file_identity in persisted_manifest_fields.items()
            if isinstance(manifest_stored_filename, str) and isinstance(manifest_file_identity, dict)
        }
    else:
        for operation_item_record in operation_item_records:
            item_operation_intent = operation_item_record.operation_item_intent or {}
            operation_result_payload = operation_item_record.operation_result_payload or {}
            stored_media_filename = item_operation_intent.get("stored_filename")
            registered_file_fingerprint = operation_result_payload.get("fingerprint")
            if isinstance(stored_media_filename, str) and isinstance(registered_file_fingerprint, dict):
                expected_file_identity_mapping[stored_media_filename] = MediaFileIdentity.decode_file_identity(registered_file_fingerprint)

    operation_stage_key = operation_item_intent.get("asset_stage_key")
    directory_identity_data = operation_item_intent.get("asset_stage_identity")
    asset_directory_identity = (
        MediaDirectoryIdentity.decode_directory_identity(directory_identity_data) if isinstance(directory_identity_data, dict) else None
    )
    if isinstance(operation_stage_key, str) and media_deletion_storage.has_asset_directory_stage(
        media_runtime_service.managed_media_paths, operation_stage_key
    ):
        media_publication_storage.remove_interrupted_asset_stage(
            media_runtime_service.managed_media_paths,
            operation_stage_key,
            expected_file_identity_mapping,
            expected_directory_identity=asset_directory_identity,
        )

    cleanup_stage_key = next(
        (
            str(operation_item_record.operation_item_intent["cleanup_stage_key"])
            for operation_item_record in operation_item_records
            if operation_item_record.operation_item_intent and operation_item_record.operation_item_intent.get("cleanup_stage_key")
        ),
        None,
    )
    if cleanup_stage_key is not None and media_deletion_storage.has_asset_directory_stage(
        media_runtime_service.managed_media_paths, cleanup_stage_key
    ):
        if len(expected_file_identity_mapping) != len(operation_item_records):
            raise ValueError("Import cleanup stage has no complete manifest")
        media_deletion_storage.recover_asset_removal(
            media_runtime_service.managed_media_paths,
            cleanup_stage_key,
            asset_media_type,
            media_asset_name,
            expected_file_identity_mapping,
            should_restore_directory=False,
        )

    # A published directory may exist even when the worker crashed before it
    # persisted the `published` item stage. It is removable only when both the
    # complete file manifest and the operation-owned directory identity match.
    asset_file_entries = media_file_reading.inspect_asset_entries(
        media_runtime_service.managed_media_paths, asset_media_type, media_asset_name
    )
    if asset_file_entries is not None:
        if len(expected_file_identity_mapping) != len(operation_item_records) or asset_directory_identity is None:
            raise ValueError("Published uncommitted import has no complete manifest")
        actual_file_entries_by_name = dict(asset_file_entries)
        if actual_file_entries_by_name != expected_file_identity_mapping:
            raise ValueError("Published uncommitted import changed before recovery")
        with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
            existing_asset_records = list(
                database_access_session.scalars(
                    select(MediaAssetRecord).where(
                        MediaAssetRecord.asset_media_type == asset_media_type,
                        MediaAssetRecord.asset_name_key == normalize_search_name_key(media_asset_name),
                    )
                )
            )
        if existing_asset_records:
            raise ValueError("Uncommitted import directory now belongs to a registered Asset")
        cleanup_stage_key = cleanup_stage_key or media_runtime_service.managed_media_paths.allocate_removal_stage_key(media_operation_id)
        _update_operation_item(
            media_runtime_service,
            media_operation_id,
            first_operation_item.operation_item_index,
            operation_item_stage="recovering",
            operation_item_intent={"cleanup_stage_key": cleanup_stage_key},
        )
        if media_deletion_storage.has_asset_directory_stage(media_runtime_service.managed_media_paths, cleanup_stage_key):
            media_deletion_storage.recover_asset_removal(
                media_runtime_service.managed_media_paths,
                cleanup_stage_key,
                asset_media_type,
                media_asset_name,
                expected_file_identity_mapping,
                should_restore_directory=False,
            )
        else:
            media_deletion_storage.stage_asset_removal(
                media_runtime_service.managed_media_paths,
                asset_media_type,
                media_asset_name,
                media_operation_id,
                expected_file_identity_mapping,
                requested_stage_key=cleanup_stage_key,
                expected_directory_identity=asset_directory_identity,
            )
            media_deletion_storage.recover_asset_removal(
                media_runtime_service.managed_media_paths,
                cleanup_stage_key,
                asset_media_type,
                media_asset_name,
                expected_file_identity_mapping,
                should_restore_directory=False,
            )

    for operation_item_record in operation_item_records:
        _delete_import_stage_file(media_runtime_service, operation_item_record)


def _delete_import_stage_file(media_runtime_service: MediaLibraryService, operation_item_record: _OperationItemSnapshot) -> None:
    """Remove one owned import stage file using its persisted fingerprint.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        operation_item_record: Import item whose stage is reconciled.

    Raises:
        ValueError: If an existing stage has no persisted identity.
    """
    operation_item_intent = operation_item_record.operation_item_intent or {}
    operation_stage_key = operation_item_intent.get("stage_key")
    if not isinstance(operation_stage_key, str) or not media_deletion_storage.has_staged_file(
        media_runtime_service.managed_media_paths, operation_stage_key
    ):
        return
    registered_file_fingerprint = (operation_item_record.operation_result_payload or {}).get("fingerprint")
    if isinstance(registered_file_fingerprint, dict):
        media_file_identity = MediaFileIdentity.decode_file_identity(registered_file_fingerprint)
        media_file_staging.remove_staged_file(
            media_runtime_service.managed_media_paths,
            StagedMediaFile(operation_stage_key, media_file_identity.media_size_bytes, media_file_identity.encode_file_identity()),
        )
    else:
        raise ValueError("Interrupted upload has no persisted file identity")


def _recover_append_files(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    registered_storage_names: set[str],
    operation_item_records: list[_OperationItemSnapshot],
) -> None:
    """Remove safely identified uncommitted files from an interrupted append.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        media_operation_id: Interrupted append operation.
        registered_storage_names: Storage names already registered on the target asset.
        operation_item_records: Snapshots for the append operation's items.

    Raises:
        Exception: The first conflict that prevents safely attributing a staged file.
    """
    recovery_conflict_error = None
    for operation_item_record in operation_item_records:
        operation_item_intent = operation_item_record.operation_item_intent or {}
        operation_result_payload = operation_item_record.operation_result_payload or {}
        operation_stage_key = operation_item_intent.get("stage_key")
        operation_target_value = operation_result_payload.get("relative_key")
        registered_file_fingerprint = operation_result_payload.get("fingerprint")
        media_asset_name = operation_item_intent.get("asset_name")
        stored_media_filename = operation_item_intent.get("stored_filename")
        try:
            if not isinstance(registered_file_fingerprint, dict):
                if operation_target_value is not None:
                    raise ValueError("Append target has no persisted identity")
                _delete_import_stage_file(media_runtime_service, operation_item_record)
                continue
            if (
                not isinstance(operation_stage_key, str)
                or not isinstance(media_asset_name, str)
                or not isinstance(stored_media_filename, str)
                or stored_media_filename.casefold() in registered_storage_names
                or operation_target_value
                != media_runtime_service.managed_media_paths.build_asset_relative_key("sequence", media_asset_name, stored_media_filename)
            ):
                raise ValueError("Append target is unknown or already registered")
            media_file_identity = MediaFileIdentity.decode_file_identity(registered_file_fingerprint)
            delete_append_stage_file(
                media_runtime_service,
                media_operation_id,
                StagedMediaFile(operation_stage_key, media_file_identity.media_size_bytes, media_file_identity.encode_file_identity()),
                operation_target_value,
            )
        except (OSError, ValueError, TypeError) as caught_operation_failure:
            # A replacement protects that file, but does not invalidate other frames' evidence.
            recovery_conflict_error = recovery_conflict_error or caught_operation_failure
    if recovery_conflict_error is not None:
        raise recovery_conflict_error


def delete_append_stage_file(
    media_runtime_service: MediaLibraryService, media_operation_id: int, staged_media_record: StagedMediaFile, operation_target_value: str
) -> None:
    """Reuse the recorded stage name so rollback itself is restartable without another checkpoint.

    Args:
        media_runtime_service: Runtime owning managed media paths.
        media_operation_id: Append operation that owns the staged file.
        staged_media_record: Persisted stage and fingerprint for the appended file.
        operation_target_value: Target relative key expected for an unregistered append.
    """
    if not media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, staged_media_record.storage_relative_key):
        try:
            media_deletion_storage.stage_file_deletion(
                media_runtime_service.managed_media_paths,
                operation_target_value,
                media_operation_id,
                MediaFileIdentity.decode_file_identity(staged_media_record.staged_file_fingerprint),
                requested_stage_key=staged_media_record.storage_relative_key,
            )
        except FileNotFoundError:
            return
    media_file_staging.remove_staged_file(media_runtime_service.managed_media_paths, staged_media_record)
