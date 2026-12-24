"""Recovery management for managed media."""

from __future__ import annotations

from ....database.repositories.assets import get_asset_file, get_asset_record
from ....database.repositories.media_operations import get_media_operation
from ....domain.operations import MediaOperationKind
from ....storage.media import MediaFileIdentity, StagedMediaFile
from ....storage.media import deletions as media_deletion_storage
from ....storage.media import reading as media_file_reading
from ....storage.media import staging as media_file_staging
from ..operations import _finish_management_operation, _list_all_operation_items
from ..recovery.snapshots import _OperationItemSnapshot, _read_operation_item_snapshot, _RecoveryAssetSnapshot
from ..repair import _commit_repair_record
from ..runtime import MediaLibraryService


def _recover_management_operation(
    media_runtime_service: MediaLibraryService, media_operation_id: int, media_operation_kind: MediaOperationKind
) -> None:
    """Load one interrupted management operation and dispatch its recovery.

    Args:
        media_runtime_service: Runtime owning the operation database and recovery storage.
        media_operation_id: Interrupted delete, frame delete, or repair operation.
        media_operation_kind: Persisted management operation kind.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
        media_operation_record = get_media_operation(database_access_session, media_operation_id)
        if media_operation_record is None or media_operation_record.media_operation_kind != media_operation_kind:
            return
        media_asset_record = (
            get_asset_record(database_access_session, media_operation_record.target_asset_id)
            if media_operation_record.target_asset_id
            else None
        )
        media_asset_record = (
            _RecoveryAssetSnapshot(
                media_asset_record.media_asset_id,
                media_asset_record.media_asset_name,
                media_asset_record.asset_media_type,
                media_asset_record.asset_row_version,
            )
            if media_asset_record is not None
            else None
        )
        operation_item_records = [
            _read_operation_item_snapshot(operation_item_record)
            for operation_item_record in _list_all_operation_items(media_runtime_service, database_access_session, media_operation_id)
        ]
        operation_receipt_record = dict(media_operation_record.media_operation_receipt or {})

    if media_operation_kind == "delete":
        _recover_asset_delete(
            media_runtime_service, media_operation_id, media_asset_record, operation_item_records, operation_receipt_record
        )
    elif media_operation_kind == "delete_frame":
        _recover_frame_delete(
            media_runtime_service, media_operation_id, media_asset_record, operation_item_records, operation_receipt_record
        )
    elif media_operation_kind == "repair":
        _recover_file_repair(
            media_runtime_service, media_operation_id, media_asset_record, operation_item_records, operation_receipt_record
        )


def _recover_asset_delete(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_asset_record: _RecoveryAssetSnapshot | None,
    operation_item_records: list[_OperationItemSnapshot],
    operation_receipt_record: dict[str, object],
) -> None:
    """Restore or finish cleanup for an interrupted asset deletion.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Interrupted asset deletion operation.
        media_asset_record: Current asset snapshot, or absent after a committed row delete.
        operation_item_records: Persisted snapshots of the deletion items.
        operation_receipt_record: Persisted operation receipt payload.
    """
    if media_asset_record is None and operation_receipt_record.get("deleted") is not True:
        raise ValueError("Asset row disappeared without a committed delete receipt")
    if media_asset_record is not None and operation_receipt_record.get("deleted") is True:
        raise ValueError("Asset row remains after a committed delete receipt")
    operation_item_intent = next(
        (operation_item_record.operation_item_intent or {} for operation_item_record in operation_item_records),
        {},
    )
    media_asset_name = media_asset_record.media_asset_name if media_asset_record is not None else operation_item_intent.get("asset_name")
    asset_media_type = media_asset_record.asset_media_type if media_asset_record is not None else operation_item_intent.get("media_type")
    operation_stage_key = next(
        (
            str(operation_item_record.operation_item_intent["stage_key"])
            for operation_item_record in operation_item_records
            if operation_item_record.operation_item_intent and operation_item_record.operation_item_intent.get("stage_key")
        ),
        None,
    )
    released_byte_count = 0
    if operation_stage_key is not None and media_deletion_storage.has_asset_directory_stage(
        media_runtime_service.managed_media_paths, operation_stage_key
    ):
        if not isinstance(media_asset_name, str) or asset_media_type not in ("image", "sequence", "video"):
            raise ValueError("Persisted asset removal has no safe target")
        expected_file_identity_mapping = {
            str(operation_item_record.operation_item_intent["stored_filename"]): MediaFileIdentity.decode_file_identity(
                operation_item_record.operation_item_intent["file_identity"]
            )
            for operation_item_record in operation_item_records
            if operation_item_record.managed_file_id is not None
            and operation_item_record.operation_item_intent
            and not bool(operation_item_record.operation_item_intent.get("missing"))
            and isinstance(operation_item_record.operation_item_intent.get("stored_filename"), str)
            and isinstance(operation_item_record.operation_item_intent.get("file_identity"), dict)
        }
        released_byte_count = media_deletion_storage.recover_asset_removal(
            media_runtime_service.managed_media_paths,
            operation_stage_key,
            asset_media_type,
            media_asset_name,
            expected_file_identity_mapping,
            should_restore_directory=media_asset_record is not None,
        )
    if media_asset_record is not None:
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status="blocked",
            is_cleanup_pending=False,
            operation_result_payload=None,
            operation_error_payload={
                "code": "asset_delete_interrupted",
                "stage": "startup_recovery",
                "reason_code": "deletion_not_committed_confirm_again",
                "request_id": None,
            },
        )
        return
    _finish_management_operation(
        media_runtime_service,
        media_operation_id,
        media_operation_status="completed",
        operation_result_payload={
            "id": int(operation_receipt_record.get("id", 0)),
            "deleted": True,
            "managed_file_count": int(operation_receipt_record.get("managed_file_count", 0)),
            "cleanup_pending": False,
            "released_bytes": released_byte_count,
        },
    )


def _recover_frame_delete(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_asset_record: _RecoveryAssetSnapshot | None,
    operation_item_records: list[_OperationItemSnapshot],
    operation_receipt_record: dict[str, object],
) -> None:
    """Restore or finish cleanup for an interrupted sequence-frame deletion.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Interrupted frame deletion operation.
        media_asset_record: Current sequence snapshot, if the asset row remains.
        operation_item_records: Persisted snapshots of the frame deletion item.
        operation_receipt_record: Persisted operation receipt payload.

    Raises:
        ValueError: If the persisted file row and deletion receipt cannot be reconciled.
    """
    operation_item_record = operation_item_records[0] if operation_item_records else None
    if operation_item_record is None or not operation_item_record.operation_item_intent:
        raise ValueError("Persisted frame deletion has no item intent")
    operation_item_intent = operation_item_record.operation_item_intent
    operation_stage_key = operation_item_intent.get("stage_key")
    storage_relative_key = operation_item_intent.get("relative_key")
    persisted_identity_mapping = operation_item_intent.get("file_identity")
    released_byte_count = 0
    has_staged_file = isinstance(operation_stage_key, str) and media_deletion_storage.has_staged_file(
        media_runtime_service.managed_media_paths, operation_stage_key
    )
    is_file_record_present = False
    if media_asset_record is not None and operation_item_record.managed_file_id is not None:
        with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
            is_file_record_present = (
                get_asset_file(
                    database_access_session,
                    media_asset_record.asset_record_identifier,
                    operation_item_record.managed_file_id,
                )
                is not None
            )
    if is_file_record_present and operation_receipt_record.get("deleted") is True:
        raise ValueError("Frame row remains after a committed delete receipt")
    if not is_file_record_present and operation_receipt_record.get("deleted") is not True:
        raise ValueError("Sequence frame disappeared without a committed delete receipt")
    if has_staged_file:
        if not isinstance(storage_relative_key, str) or not isinstance(persisted_identity_mapping, dict):
            raise ValueError("Persisted frame deletion has no safe file identity")
        deleted_file_identity = MediaFileIdentity.decode_file_identity(persisted_identity_mapping)
        if is_file_record_present:
            media_deletion_storage.restore_staged_file(
                media_runtime_service.managed_media_paths, str(operation_stage_key), storage_relative_key, deleted_file_identity
            )
        else:
            released_byte_count = media_deletion_storage.remove_staged_file(
                media_runtime_service.managed_media_paths,
                str(operation_stage_key),
                storage_relative_key,
                deleted_file_identity,
            )
    if is_file_record_present:
        _finish_management_operation(
            media_runtime_service,
            media_operation_id,
            media_operation_status="blocked",
            is_cleanup_pending=False,
            operation_result_payload=None,
            operation_error_payload={
                "code": "frame_delete_interrupted",
                "stage": "startup_recovery",
                "reason_code": "deletion_not_committed_confirm_again",
                "request_id": None,
            },
        )
        return
    operation_receipt_record.update({"deleted": True, "cleanup_pending": False, "released_bytes": released_byte_count})
    _finish_management_operation(
        media_runtime_service, media_operation_id, media_operation_status="completed", operation_result_payload=operation_receipt_record
    )


def _recover_file_repair(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    media_asset_record: _RecoveryAssetSnapshot | None,
    operation_item_records: list[_OperationItemSnapshot],
    operation_receipt_record: dict[str, object],
) -> None:
    """Reconcile staged, published, or committed state for an interrupted repair.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Interrupted repair operation.
        media_asset_record: Current asset snapshot required for commit or conflict checks.
        operation_item_records: Persisted snapshots of the repair item.
        operation_receipt_record: Persisted operation receipt payload.

    Raises:
        ValueError: If persisted repair intent and physical or registered state disagree.
    """
    operation_item_record = operation_item_records[0] if operation_item_records else None
    if (
        media_asset_record is None
        or operation_item_record is None
        or not operation_item_record.operation_item_intent
        or operation_item_record.managed_file_id is None
    ):
        raise ValueError("Persisted repair has no current target")
    operation_item_intent = operation_item_record.operation_item_intent
    storage_relative_key = operation_item_intent.get("relative_key")
    if not isinstance(storage_relative_key, str):
        raise ValueError("Persisted repair has no relative target")
    persisted_staged_fingerprint = operation_item_intent.get("staged_fingerprint")
    candidate_file_identity = (
        MediaFileIdentity.decode_file_identity(persisted_staged_fingerprint) if isinstance(persisted_staged_fingerprint, dict) else None
    )
    if operation_item_intent.get("published_fingerprint", persisted_staged_fingerprint) != persisted_staged_fingerprint:
        raise ValueError("Repair publication differs from staged identity")
    try:
        media_file_identity = media_file_reading.read_managed_file_identity(media_runtime_service.managed_media_paths, storage_relative_key)
    except FileNotFoundError:
        media_file_identity = None

    if operation_receipt_record.get("repaired") is True:
        with media_runtime_service.database_transaction_manager.open_read_session() as database_access_session:
            managed_file_record = get_asset_file(
                database_access_session,
                media_asset_record.asset_record_identifier,
                operation_item_record.managed_file_id,
            )
            if (
                operation_item_record.operation_item_stage != "committed"
                or candidate_file_identity is None
                or media_file_identity != candidate_file_identity
                or managed_file_record is None
                or managed_file_record.managed_file_registered_fingerprint != persisted_staged_fingerprint
                or managed_file_record.managed_file_size_bytes != candidate_file_identity.media_size_bytes
                or media_asset_record.asset_row_version != operation_receipt_record.get("row_version")
            ):
                raise ValueError("Repair row and operation receipt disagree")
        _finish_management_operation(
            media_runtime_service, media_operation_id, media_operation_status="completed", operation_result_payload=operation_receipt_record
        )
        return

    cleanup_stage_key = operation_item_intent.get("cleanup_stage_key")
    if isinstance(cleanup_stage_key, str):
        if candidate_file_identity is None:
            raise ValueError("Repair rollback has no persisted identity")
        if media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, cleanup_stage_key):
            media_deletion_storage.remove_staged_file(
                media_runtime_service.managed_media_paths, cleanup_stage_key, storage_relative_key, candidate_file_identity
            )
        elif media_file_identity == candidate_file_identity:
            accepted_deletion_operation = media_deletion_storage.stage_file_deletion(
                media_runtime_service.managed_media_paths,
                storage_relative_key,
                media_operation_id,
                candidate_file_identity,
                requested_stage_key=cleanup_stage_key,
            )
            media_deletion_storage.remove_staged_file(
                media_runtime_service.managed_media_paths,
                accepted_deletion_operation.deletion_stage_key,
                accepted_deletion_operation.original_relative_key,
                accepted_deletion_operation.expected_file_identity,
            )
    elif media_file_identity is not None and media_file_identity == candidate_file_identity:
        operation_result_payload = _commit_repair_record(
            media_runtime_service,
            media_operation_id,
            media_asset_record.asset_record_identifier,
            operation_item_record.managed_file_id,
            media_file_identity,
        )
        _finish_management_operation(
            media_runtime_service, media_operation_id, media_operation_status="completed", operation_result_payload=operation_result_payload
        )
        return

    operation_stage_key = operation_item_intent.get("stage_key")
    if isinstance(operation_stage_key, str) and media_deletion_storage.has_staged_file(
        media_runtime_service.managed_media_paths, operation_stage_key
    ):
        if candidate_file_identity is None:
            raise ValueError("Repair stage identity was not persisted")
        media_file_staging.remove_staged_file(
            media_runtime_service.managed_media_paths,
            StagedMediaFile(operation_stage_key, candidate_file_identity.media_size_bytes, candidate_file_identity.encode_file_identity()),
        )
    _finish_management_operation(
        media_runtime_service,
        media_operation_id,
        media_operation_status="blocked",
        is_cleanup_pending=False,
        operation_result_payload=None,
        operation_error_payload={
            "code": "repair_source_reselection_required",
            "stage": "startup_recovery",
            "reason_code": "external_source_not_resumed",
            "request_id": None,
        },
    )
