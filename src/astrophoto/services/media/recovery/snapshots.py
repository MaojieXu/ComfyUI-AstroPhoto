"""Recovery snapshots for managed media."""

from __future__ import annotations

from dataclasses import dataclass

from ....database.models.media_operations import MediaOperationItemRecord
from ....domain.assets import AssetMediaType


@dataclass(frozen=True, slots=True)
class _RecoveryAssetSnapshot:
    """Persisted asset fields needed to reconcile an interrupted operation."""

    asset_record_identifier: int
    media_asset_name: str
    asset_media_type: AssetMediaType
    asset_row_version: int


@dataclass(frozen=True, slots=True)
class _OperationItemSnapshot:
    """Detached operation-item fields needed across recovery read sessions."""

    operation_item_index: int
    operation_unit_index: int
    media_asset_id: int | None
    managed_file_id: int | None
    operation_item_stage: str
    operation_item_intent: dict[str, object] | None
    operation_result_payload: dict[str, object] | None
    operation_error_payload: dict[str, object] | None


def _read_operation_item_snapshot(operation_item_record: MediaOperationItemRecord) -> _OperationItemSnapshot:
    """Detach one operation item from its expiring read session.

    Args:
        operation_item_record: ORM item loaded for recovery inspection.

    Returns:
        Immutable snapshot of stage, intent, receipt, and error facts.
    """
    return _OperationItemSnapshot(
        operation_item_record.operation_item_index,
        operation_item_record.operation_unit_index,
        operation_item_record.media_asset_id,
        operation_item_record.managed_file_id,
        operation_item_record.media_operation_item_stage,
        dict(operation_item_record.media_operation_item_intent) if operation_item_record.media_operation_item_intent is not None else None,
        dict(operation_item_record.operation_item_receipt) if operation_item_record.operation_item_receipt is not None else None,
        dict(operation_item_record.media_operation_item_error) if operation_item_record.media_operation_item_error is not None else None,
    )
