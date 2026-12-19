"""Session-scoped persistence for media operations and their work units."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ....domain.operations import MediaOperationKind, OperationCallerScope, OperationPhase, OperationStatus
from ...models.media_operations import AssetOperation, AssetOperationItem

type OperationView = Literal["active", "attention", "all"]

_ACTIVE_STATUSES = ("queued", "running")
_ATTENTION_STATUSES = ("paused", "blocked", "failed", "partial", "unconfirmed")
_OPERATION_FIELDS = frozenset(
    {
        "status",
        "phase",
        "cancel_requested",
        "cleanup_pending",
        "preview_id",
        "target_asset_id",
        "total",
        "processed",
        "retry_receipts",
        "receipt",
        "error",
    }
)
_ITEM_FIELDS = frozenset({"unit_index", "asset_id", "file_id", "stage", "intent", "result", "error"})


@dataclass(frozen=True, slots=True)
class OperationCreate:
    kind: MediaOperationKind
    caller_scope: OperationCallerScope
    idempotency_key: str
    request_digest: str
    status: OperationStatus = "queued"
    phase: OperationPhase = "queued"
    cancel_requested: bool = False
    cleanup_pending: bool = False
    preview_id: str | None = None
    target_asset_id: int | None = None
    total: int | None = None
    processed: int = 0
    retry_receipts: dict[str, object] | None = None
    receipt: dict[str, object] | None = None
    error: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class OperationItemCreate:
    item_index: int
    unit_index: int
    stage: str
    asset_id: int | None = None
    file_id: int | None = None
    intent: dict[str, object] | None = None
    result: dict[str, object] | None = None
    error: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class OperationPage:
    items: list[AssetOperation]
    total: int
    active_count: int
    next_key: tuple[str, int] | None


@dataclass(frozen=True, slots=True)
class OperationItemsPage:
    items: list[AssetOperationItem]
    total: int
    next_key: int | None


def create_operation(
    session: Session,
    data: OperationCreate,
    items: Sequence[OperationItemCreate] = (),
) -> AssetOperation:
    """Insert an operation and its initial items in the caller's write transaction."""
    operation = AssetOperation(
        kind=data.kind,
        caller_scope=data.caller_scope,
        idempotency_key=data.idempotency_key,
        request_digest=data.request_digest,
        status=data.status,
        phase=data.phase,
        cancel_requested=data.cancel_requested,
        cleanup_pending=data.cleanup_pending,
        preview_id=data.preview_id,
        target_asset_id=data.target_asset_id,
        total=data.total,
        processed=data.processed,
        retry_receipts=data.retry_receipts if data.retry_receipts is not None else {},
        receipt=data.receipt,
        error=data.error,
    )
    session.add(operation)
    session.flush()
    add_operation_items(session, operation.id, items)
    return operation


def add_operation_items(
    session: Session,
    operation_id: int,
    items: Sequence[OperationItemCreate],
) -> None:
    if not items:
        return
    session.add_all(
        AssetOperationItem(
            operation_id=operation_id,
            item_index=item.item_index,
            unit_index=item.unit_index,
            asset_id=item.asset_id,
            file_id=item.file_id,
            stage=item.stage,
            intent=item.intent,
            result=item.result,
            error=item.error,
        )
        for item in items
    )
    session.flush()


def get_operation(session: Session, operation_id: int) -> AssetOperation | None:
    return session.get(AssetOperation, operation_id)


def find_operation(
    session: Session,
    kind: MediaOperationKind,
    caller_scope: OperationCallerScope,
    idempotency_key: str,
) -> AssetOperation | None:
    statement = select(AssetOperation).where(
        AssetOperation.kind == kind,
        AssetOperation.caller_scope == caller_scope,
        AssetOperation.idempotency_key == idempotency_key,
    )
    return session.scalar(statement)


def find_operation_by_preview(
    session: Session,
    caller_scope: OperationCallerScope,
    preview_id: str,
) -> AssetOperation | None:
    statement = select(AssetOperation).where(
        AssetOperation.caller_scope == caller_scope,
        AssetOperation.preview_id == preview_id,
    )
    return session.scalar(statement)


def list_operations(
    session: Session,
    *,
    caller_scope: OperationCallerScope | None = None,
    kind: MediaOperationKind | None = None,
    view: OperationView = "all",
    after: tuple[str, int] | None = None,
    limit: int = 50,
) -> OperationPage:
    statement = select(AssetOperation)
    if caller_scope is not None:
        statement = statement.where(AssetOperation.caller_scope == caller_scope)
    if kind is not None:
        statement = statement.where(AssetOperation.kind == kind)
    if view == "active":
        statement = statement.where(AssetOperation.status.in_(_ACTIVE_STATUSES))
    elif view == "attention":
        statement = statement.where(or_(AssetOperation.status.in_(_ATTENTION_STATUSES), AssetOperation.cleanup_pending.is_(True)))
    elif view != "all":
        raise ValueError("Invalid operation view")

    total = session.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    active_filters = [AssetOperation.status.in_(_ACTIVE_STATUSES)]
    if caller_scope is not None:
        active_filters.append(AssetOperation.caller_scope == caller_scope)
    if kind is not None:
        active_filters.append(AssetOperation.kind == kind)
    active_count = session.scalar(select(func.count()).select_from(AssetOperation).where(*active_filters)) or 0

    if after is not None:
        created_at, operation_id = after
        statement = statement.where(
            or_(
                AssetOperation.created_at_utc < created_at,
                and_(AssetOperation.created_at_utc == created_at, AssetOperation.id < operation_id),
            )
        )
    items = list(session.scalars(statement.order_by(AssetOperation.created_at_utc.desc(), AssetOperation.id.desc()).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        last = items[-1]
        next_key = (last.created_at_utc, last.id)
    return OperationPage(items, total, active_count, next_key)


def list_operation_items(
    session: Session,
    operation_id: int,
    *,
    after: int | None = None,
    unit_indices: Collection[int] | None = None,
    limit: int = 100,
) -> OperationItemsPage:
    statement = select(AssetOperationItem).where(AssetOperationItem.operation_id == operation_id)
    if unit_indices is not None:
        if not unit_indices:
            return OperationItemsPage([], 0, None)
        statement = statement.where(AssetOperationItem.unit_index.in_(unit_indices))
    total = session.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    if after is not None:
        statement = statement.where(AssetOperationItem.item_index > after)
    items = list(session.scalars(statement.order_by(AssetOperationItem.item_index).limit(limit + 1)))
    next_key = None
    if len(items) > limit:
        items.pop()
        next_key = items[-1].item_index
    return OperationItemsPage(items, total, next_key)


def update_operation(session: Session, operation_id: int, changes: Mapping[str, object]) -> AssetOperation | None:
    operation = session.get(AssetOperation, operation_id)
    if operation is None:
        return None
    unknown = changes.keys() - _OPERATION_FIELDS
    if unknown:
        raise ValueError(f"Unsupported operation fields: {sorted(unknown)}")
    for field, value in changes.items():
        setattr(operation, field, value)
    return operation


def update_operation_item(
    session: Session,
    operation_id: int,
    item_index: int,
    changes: Mapping[str, object],
) -> AssetOperationItem | None:
    item = session.get(AssetOperationItem, (operation_id, item_index))
    if item is None:
        return None
    unknown = changes.keys() - _ITEM_FIELDS
    if unknown:
        raise ValueError(f"Unsupported operation item fields: {sorted(unknown)}")
    for field, value in changes.items():
        if field == "intent" and isinstance(value, Mapping) and changes.get("stage") != "queued":
            value = {**(item.intent or {}), **value}
        setattr(item, field, value)
    return item


def request_cancel(session: Session, operation_id: int) -> AssetOperation | None:
    return update_operation(session, operation_id, {"cancel_requested": True})
