"""Detach persisted media checkpoints for recovery and export verification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from ....domain.assets import AssetMediaType
from ..operations import _list_all_operation_items
from ..runtime import MediaLibraryService


@dataclass(frozen=True, slots=True)
class _RecoveryAssetSnapshot:
    """Persisted asset fields needed to reconcile an interrupted operation."""

    media_asset_id: int
    media_asset_name: str
    asset_media_type: AssetMediaType
    asset_row_version: int


@dataclass(frozen=True, slots=True)
class _OperationItemSnapshot:
    """One checkpoint with shallow copies of its optional JSON objects."""

    operation_item_index: int
    operation_unit_index: int
    media_asset_id: int | None
    managed_file_id: int | None
    operation_item_stage: str
    operation_item_intent: dict[str, object] | None
    operation_result_payload: dict[str, object] | None
    operation_error_payload: dict[str, object] | None


def _load_operation_item_snapshots(
    media_runtime_service: MediaLibraryService, database_read_session: Session, media_operation_id: int
) -> list[_OperationItemSnapshot]:
    """Read every checkpoint in item order before the caller closes the session.

    Args:
        media_runtime_service: Library whose plan limit bounds individual page reads.
        database_read_session: Session shared with the operation and receipt lookup.
        media_operation_id: Operation being reconciled.

    Returns:
        Detached checkpoints preserving absent and empty JSON objects.
    """
    operation_item_snapshots = []
    for operation_item_record in _list_all_operation_items(media_runtime_service, database_read_session, media_operation_id):
        saved_item_intent = operation_item_record.media_operation_item_intent
        saved_item_receipt = operation_item_record.operation_item_receipt
        saved_item_error = operation_item_record.media_operation_item_error
        operation_item_snapshots.append(
            _OperationItemSnapshot(
                operation_item_record.operation_item_index,
                operation_item_record.operation_unit_index,
                operation_item_record.media_asset_id,
                operation_item_record.managed_file_id,
                operation_item_record.media_operation_item_stage,
                dict(saved_item_intent) if saved_item_intent is not None else None,
                dict(saved_item_receipt) if saved_item_receipt is not None else None,
                dict(saved_item_error) if saved_item_error is not None else None,
            )
        )
    return operation_item_snapshots


def _find_directory_stage_key(
    operation_item_snapshots: list[_OperationItemSnapshot], stage_key_field: Literal["stage_key", "cleanup_stage_key"]
) -> str | None:
    """Find the first recorded directory move for a single asset.

    Args:
        operation_item_snapshots: Ordered checkpoints of a deletion or one import unit.
        stage_key_field: Original deletion stage or compensating import cleanup stage.

    Returns:
        Stored key for the storage layer to verify, or None before a move was planned.
    """
    for item_recovery_snapshot in operation_item_snapshots:
        operation_item_intent = item_recovery_snapshot.operation_item_intent
        if operation_item_intent and operation_item_intent.get(stage_key_field):
            return str(operation_item_intent[stage_key_field])
    return None
