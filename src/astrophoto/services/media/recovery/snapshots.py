"""Recovery snapshots for managed media."""

from __future__ import annotations

from dataclasses import dataclass

from ....database.models.media_operations import MediaOperationItemRecord
from ....domain.assets import AssetMediaType


@dataclass(frozen=True, slots=True)
class _AssetSnapshot:
    id: int
    name: str
    media_type: AssetMediaType
    row_version: int


@dataclass(frozen=True, slots=True)
class _OperationItemSnapshot:
    item_index: int
    unit_index: int
    asset_id: int | None
    file_id: int | None
    stage: str
    intent: dict[str, object] | None
    result: dict[str, object] | None
    error: dict[str, object] | None


def _operation_item_snapshot(item: MediaOperationItemRecord) -> _OperationItemSnapshot:
    return _OperationItemSnapshot(
        item.operation_item_index,
        item.operation_unit_index,
        item.media_asset_id,
        item.managed_file_id,
        item.media_operation_item_stage,
        dict(item.media_operation_item_intent) if item.media_operation_item_intent is not None else None,
        dict(item.operation_item_receipt) if item.operation_item_receipt is not None else None,
        dict(item.media_operation_item_error) if item.media_operation_item_error is not None else None,
    )
