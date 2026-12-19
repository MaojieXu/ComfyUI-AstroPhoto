"""Recovery snapshots for managed media."""

from __future__ import annotations

from dataclasses import dataclass

from ....database.models.media_operations import AssetOperationItem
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


def _operation_item_snapshot(item: AssetOperationItem) -> _OperationItemSnapshot:
    return _OperationItemSnapshot(
        item.item_index,
        item.unit_index,
        item.asset_id,
        item.file_id,
        item.stage,
        dict(item.intent) if item.intent is not None else None,
        dict(item.result) if item.result is not None else None,
        dict(item.error) if item.error is not None else None,
    )
