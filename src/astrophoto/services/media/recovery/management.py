"""Reconcile interrupted asset deletions, frame deletions and file repairs."""

from __future__ import annotations

from ....database.repositories.assets import get_asset_file, get_asset_record
from ....database.repositories.media_operations import get_media_operation
from ....domain.assets import ASSET_MEDIA_TYPES
from ....domain.operations import MediaOperationKind
from ....storage.media import MediaDirectoryIdentity, MediaFileIdentity, StagedMediaFile
from ....storage.media import deletions as media_deletion_storage
from ....storage.media import reading as media_file_reading
from ....storage.media import staging as media_file_staging
from ..operations import _finish_management_operation
from ..repair import _commit_repair_record
from ..runtime import MediaLibraryService
from .snapshots import _find_directory_stage_key, _load_operation_item_snapshots, _OperationItemSnapshot, _RecoveryAssetSnapshot


def _recover_management_operation(
    media_runtime_service: MediaLibraryService, media_operation_id: int, media_operation_kind: MediaOperationKind
) -> None:
    """Load one interrupted management operation and dispatch its recovery.

    Args:
        media_runtime_service: Runtime owning the operation database and recovery storage.
        media_operation_id: Interrupted delete, frame delete, or repair operation.
        media_operation_kind: Persisted management operation kind.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        media_operation_record = get_media_operation(database_read_session, media_operation_id)
        if media_operation_record is None or media_operation_record.media_operation_kind != media_operation_kind:
            return
        media_asset_record = (
            get_asset_record(database_read_session, media_operation_record.target_asset_id)
            if media_operation_record.target_asset_id
            else None
        )
        recovery_asset_snapshot = (
            _RecoveryAssetSnapshot(
                media_asset_record.media_asset_id,
                media_asset_record.media_asset_name,
                media_asset_record.asset_media_type,
                media_asset_record.asset_row_version,
            )
            if media_asset_record is not None
            else None
        )
        operation_item_snapshots = _load_operation_item_snapshots(media_runtime_service, database_read_session, media_operation_id)
        saved_operation_receipt = dict(media_operation_record.media_operation_receipt or {})
        registered_file_snapshot = None
        if (
            recovery_asset_snapshot
            and operation_item_snapshots
            and (media_operation_kind == "delete_frame" or saved_operation_receipt.get("repaired") is True)
        ):
            managed_file_id = operation_item_snapshots[0].managed_file_id
            if managed_file_id is not None:
                managed_file_record = get_asset_file(database_read_session, recovery_asset_snapshot.media_asset_id, managed_file_id)
                if managed_file_record is not None:
                    registered_file_snapshot = (
                        dict(managed_file_record.managed_file_registered_fingerprint),
                        managed_file_record.managed_file_size_bytes,
                    )

    if operation_item_snapshots:
        target_location_id = (operation_item_snapshots[0].operation_item_intent or {}).get("storage_location_id")
        if target_location_id is None:
            raise ValueError("Missing storage assignment")
        media_runtime_service = media_runtime_service.bind_media_location(target_location_id)
    if media_operation_kind == "delete":
        _recover_asset_delete(
            media_runtime_service, media_operation_id, recovery_asset_snapshot, operation_item_snapshots, saved_operation_receipt
        )
    elif media_operation_kind == "delete_frame":
        _recover_frame_delete(
            media_runtime_service,
            media_operation_id,
            registered_file_snapshot is not None,
            operation_item_snapshots,
            saved_operation_receipt,
        )
    elif media_operation_kind == "repair":
        _recover_file_repair(
            media_runtime_service,
            media_operation_id,
            recovery_asset_snapshot,
            operation_item_snapshots,
            saved_operation_receipt,
            registered_file_snapshot,
        )


def _mark_interrupted_deletion(media_runtime_service: MediaLibraryService, media_operation_id: int, deletion_error_code: str) -> None:
    """Require a new confirmation after restoring an uncommitted deletion.

    Args:
        media_runtime_service: Runtime that owns the operation.
        media_operation_id: Deletion with no remaining cleanup.
        deletion_error_code: Public code distinguishing a frame from an entire asset.
    """
    _finish_management_operation(
        media_runtime_service,
        media_operation_id,
        media_operation_status="blocked",
        is_cleanup_pending=False,
        operation_result_payload=None,
        operation_error_payload={
            "code": deletion_error_code,
            "stage": "startup_recovery",
            "reason_code": "deletion_not_committed_confirm_again",
            "request_id": None,
        },
    )


def _recover_asset_delete(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    recovery_asset_snapshot: _RecoveryAssetSnapshot | None,
    operation_item_snapshots: list[_OperationItemSnapshot],
    saved_operation_receipt: dict[str, object],
) -> None:
    """Restore or finish cleanup for an interrupted asset deletion.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Interrupted asset deletion operation.
        recovery_asset_snapshot: Current asset snapshot, or absent after a committed row delete.
        operation_item_snapshots: File checkpoints in the deletion manifest.
        saved_operation_receipt: Receipt recorded with the asset deletion.
    """
    is_deletion_committed = saved_operation_receipt.get("deleted") is True
    first_item_intent = (operation_item_snapshots[0].operation_item_intent or {}) if operation_item_snapshots else {}
    if recovery_asset_snapshot is None:
        if not is_deletion_committed:
            raise ValueError("Asset row disappeared without a committed delete receipt")
        media_asset_name = first_item_intent.get("asset_name")
        asset_media_type = first_item_intent.get("media_type")
    else:
        if is_deletion_committed:
            raise ValueError("Asset row remains after a committed delete receipt")
        media_asset_name = recovery_asset_snapshot.media_asset_name
        asset_media_type = recovery_asset_snapshot.asset_media_type
    operation_stage_key = _find_directory_stage_key(operation_item_snapshots, "stage_key")
    released_byte_count = 0
    if operation_stage_key is not None and media_deletion_storage.has_asset_directory_stage(
        media_runtime_service.managed_media_paths, operation_stage_key
    ):
        if not isinstance(media_asset_name, str) or asset_media_type not in ASSET_MEDIA_TYPES:
            raise ValueError("Persisted asset removal has no safe target")
        recorded_directory_identity = first_item_intent.get("removal_directory_identity")
        if not isinstance(recorded_directory_identity, dict):
            raise ValueError("Asset removal stage has no original directory identity")
        expected_identities_by_name: dict[str, MediaFileIdentity] = {}
        for item_recovery_snapshot in operation_item_snapshots:
            file_deletion_intent = item_recovery_snapshot.operation_item_intent
            if item_recovery_snapshot.managed_file_id is None or not file_deletion_intent or file_deletion_intent.get("missing"):
                continue
            stored_file_name = file_deletion_intent.get("stored_filename")
            recorded_file_fingerprint = file_deletion_intent.get("file_identity")
            if isinstance(stored_file_name, str) and isinstance(recorded_file_fingerprint, dict):
                expected_identities_by_name[stored_file_name] = MediaFileIdentity.decode_file_identity(recorded_file_fingerprint)
        released_byte_count = media_deletion_storage.recover_asset_removal(
            media_runtime_service.managed_media_paths,
            operation_stage_key,
            asset_media_type,
            media_asset_name,
            expected_identities_by_name,
            expected_directory_identity=MediaDirectoryIdentity.decode_directory_identity(recorded_directory_identity),
            should_restore_directory=recovery_asset_snapshot is not None,
        )
    if recovery_asset_snapshot is not None:
        _mark_interrupted_deletion(media_runtime_service, media_operation_id, "asset_delete_interrupted")
        return
    _finish_management_operation(
        media_runtime_service,
        media_operation_id,
        media_operation_status="completed",
        operation_result_payload={
            "id": int(saved_operation_receipt.get("id", 0)),
            "deleted": True,
            "managed_file_count": int(saved_operation_receipt.get("managed_file_count", 0)),
            "cleanup_pending": False,
            "released_bytes": released_byte_count,
        },
    )


def _recover_frame_delete(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    is_file_record_present: bool,
    operation_item_snapshots: list[_OperationItemSnapshot],
    saved_operation_receipt: dict[str, object],
) -> None:
    """Restore or finish cleanup for an interrupted sequence-frame deletion.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Interrupted frame deletion operation.
        is_file_record_present: Whether the original frame remains in the same database snapshot.
        operation_item_snapshots: Persisted checkpoints for the frame deletion.
        saved_operation_receipt: Receipt from the interrupted frame deletion.

    Raises:
        ValueError: If the persisted file row and deletion receipt cannot be reconciled.
    """
    frame_item_snapshot = operation_item_snapshots[0] if operation_item_snapshots else None
    if frame_item_snapshot is None or not frame_item_snapshot.operation_item_intent:
        raise ValueError("Persisted frame deletion has no item intent")
    operation_item_intent = frame_item_snapshot.operation_item_intent
    operation_stage_key = operation_item_intent.get("stage_key")
    storage_relative_key = operation_item_intent.get("relative_key")
    persisted_identity_mapping = operation_item_intent.get("file_identity")
    released_byte_count = 0
    has_staged_file = isinstance(operation_stage_key, str) and media_deletion_storage.has_staged_file(
        media_runtime_service.managed_media_paths, operation_stage_key
    )
    is_deletion_committed = saved_operation_receipt.get("deleted") is True
    if is_file_record_present and is_deletion_committed:
        raise ValueError("Frame row remains after a committed delete receipt")
    if not is_file_record_present and not is_deletion_committed:
        raise ValueError("Sequence frame disappeared without a committed delete receipt")
    if has_staged_file:
        if not isinstance(storage_relative_key, str) or not isinstance(persisted_identity_mapping, dict):
            raise ValueError("Persisted frame deletion has no safe file identity")
        expected_frame_identity = MediaFileIdentity.decode_file_identity(persisted_identity_mapping)
        if is_file_record_present:
            media_deletion_storage.restore_staged_file(
                media_runtime_service.managed_media_paths, operation_stage_key, storage_relative_key, expected_frame_identity
            )
        else:
            released_byte_count = media_deletion_storage.remove_staged_file(
                media_runtime_service.managed_media_paths,
                operation_stage_key,
                storage_relative_key,
                expected_frame_identity,
            )
    if is_file_record_present:
        _mark_interrupted_deletion(media_runtime_service, media_operation_id, "frame_delete_interrupted")
        return
    saved_operation_receipt.update({"deleted": True, "cleanup_pending": False, "released_bytes": released_byte_count})
    _finish_management_operation(
        media_runtime_service, media_operation_id, media_operation_status="completed", operation_result_payload=saved_operation_receipt
    )


def _recover_file_repair(
    media_runtime_service: MediaLibraryService,
    media_operation_id: int,
    recovery_asset_snapshot: _RecoveryAssetSnapshot | None,
    operation_item_snapshots: list[_OperationItemSnapshot],
    saved_operation_receipt: dict[str, object],
    registered_file_snapshot: tuple[dict[str, object], int] | None,
) -> None:
    """Reconcile staged, published, or committed state for an interrupted repair.

    Args:
        media_runtime_service: Runtime owning the operation database and storage.
        media_operation_id: Interrupted repair operation.
        recovery_asset_snapshot: Current asset snapshot required for commit or conflict checks.
        operation_item_snapshots: Persisted repair checkpoints.
        saved_operation_receipt: Receipt from the interrupted repair.
        registered_file_snapshot: Fingerprint and size read alongside a committed repair receipt.

    Raises:
        ValueError: If persisted repair intent and physical or registered state disagree.
    """
    repair_item_snapshot = operation_item_snapshots[0] if operation_item_snapshots else None
    if (
        recovery_asset_snapshot is None
        or repair_item_snapshot is None
        or not repair_item_snapshot.operation_item_intent
        or repair_item_snapshot.managed_file_id is None
    ):
        raise ValueError("Persisted repair has no current target")
    operation_item_intent = repair_item_snapshot.operation_item_intent
    storage_relative_key = operation_item_intent.get("relative_key")
    if not isinstance(storage_relative_key, str):
        raise ValueError("Persisted repair has no relative target")
    persisted_staged_fingerprint = operation_item_intent.get("staged_fingerprint")
    staged_repair_identity = (
        MediaFileIdentity.decode_file_identity(persisted_staged_fingerprint) if isinstance(persisted_staged_fingerprint, dict) else None
    )
    if operation_item_intent.get("published_fingerprint", persisted_staged_fingerprint) != persisted_staged_fingerprint:
        raise ValueError("Repair publication differs from staged identity")
    try:
        observed_file_identity = media_file_reading.read_managed_file_identity(
            media_runtime_service.managed_media_paths, storage_relative_key
        )
    except FileNotFoundError:
        observed_file_identity = None

    if saved_operation_receipt.get("repaired") is True:
        if (
            repair_item_snapshot.operation_item_stage != "committed"
            or staged_repair_identity is None
            or observed_file_identity != staged_repair_identity
            or registered_file_snapshot != (persisted_staged_fingerprint, staged_repair_identity.media_size_bytes)
            or recovery_asset_snapshot.asset_row_version != saved_operation_receipt.get("row_version")
        ):
            raise ValueError("Repair row and operation receipt disagree")
        _finish_management_operation(
            media_runtime_service, media_operation_id, media_operation_status="completed", operation_result_payload=saved_operation_receipt
        )
        return

    cleanup_stage_key = operation_item_intent.get("cleanup_stage_key")
    if isinstance(cleanup_stage_key, str):
        if staged_repair_identity is None:
            raise ValueError("Repair rollback has no persisted identity")
        if media_deletion_storage.has_staged_file(media_runtime_service.managed_media_paths, cleanup_stage_key):
            media_deletion_storage.remove_staged_file(
                media_runtime_service.managed_media_paths, cleanup_stage_key, storage_relative_key, staged_repair_identity
            )
        elif observed_file_identity == staged_repair_identity:
            staged_repair_deletion = media_deletion_storage.stage_file_deletion(
                media_runtime_service.managed_media_paths,
                storage_relative_key,
                media_operation_id,
                staged_repair_identity,
                requested_stage_key=cleanup_stage_key,
            )
            media_deletion_storage.remove_staged_file(
                media_runtime_service.managed_media_paths,
                staged_repair_deletion.deletion_stage_key,
                staged_repair_deletion.original_relative_key,
                staged_repair_deletion.expected_file_identity,
            )
    elif observed_file_identity is not None and observed_file_identity == staged_repair_identity:
        committed_repair_receipt = _commit_repair_record(
            media_runtime_service,
            media_operation_id,
            recovery_asset_snapshot.media_asset_id,
            repair_item_snapshot.managed_file_id,
            observed_file_identity,
        )
        _finish_management_operation(
            media_runtime_service, media_operation_id, media_operation_status="completed", operation_result_payload=committed_repair_receipt
        )
        return

    operation_stage_key = operation_item_intent.get("stage_key")
    if isinstance(operation_stage_key, str) and media_deletion_storage.has_staged_file(
        media_runtime_service.managed_media_paths, operation_stage_key
    ):
        if staged_repair_identity is None:
            raise ValueError("Repair stage identity was not persisted")
        media_file_staging.remove_staged_file(
            media_runtime_service.managed_media_paths,
            StagedMediaFile(operation_stage_key, staged_repair_identity),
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
