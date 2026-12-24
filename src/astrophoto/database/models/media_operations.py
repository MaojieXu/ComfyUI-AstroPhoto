"""Durable media operation receipts and their per-input progress rows."""

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...domain.operations import MEDIA_OPERATION_KINDS, OPERATION_CALLER_SCOPES, OPERATION_PHASES, OPERATION_STATUSES
from .base import Base, TimestampMixin, WholeNumber

_MAX_ID = 9_007_199_254_740_991
_JSON_OBJECT = "{column} IS NULL OR (jsonb_typeof({column}) = 'object')"


class AssetOperation(TimestampMixin, Base):
    """Track publication or cleanup of a media operation."""

    __tablename__ = "asset_operations"
    __table_args__ = (
        UniqueConstraint("caller_scope", "kind", "idempotency_key", name="uq_asset_operations_idempotency"),
        CheckConstraint("id BETWEEN 1 AND 9007199254740991", name="ck_asset_operations_safe_id"),
        CheckConstraint(column("kind").in_(MEDIA_OPERATION_KINDS), name="ck_asset_operations_kind"),
        CheckConstraint(column("caller_scope").in_(OPERATION_CALLER_SCOPES), name="ck_asset_operations_caller_scope"),
        CheckConstraint(column("status").in_(OPERATION_STATUSES), name="ck_asset_operations_status"),
        CheckConstraint(column("phase").in_(OPERATION_PHASES), name="ck_asset_operations_phase"),
        CheckConstraint("trim(idempotency_key) <> ''", name="ck_asset_operations_key"),
        CheckConstraint("request_digest ~ '^[0-9a-f]{64}$'", name="ck_asset_operations_digest"),
        CheckConstraint("preview_id IS NULL OR trim(preview_id) <> ''", name="ck_asset_operations_preview"),
        CheckConstraint(
            f"target_asset_id IS NULL OR (target_asset_id BETWEEN 1 AND {_MAX_ID})",
            name="ck_asset_operations_asset_id",
        ),
        CheckConstraint("total IS NULL OR (total >= 0)", name="ck_asset_operations_total"),
        CheckConstraint("processed >= 0", name="ck_asset_operations_processed"),
        CheckConstraint("total IS NULL OR processed <= total", name="ck_asset_operations_progress"),
        CheckConstraint(_JSON_OBJECT.format(column="retry_receipts"), name="ck_asset_operations_retry_object"),
        CheckConstraint(_JSON_OBJECT.format(column="receipt"), name="ck_asset_operations_receipt_object"),
        CheckConstraint(_JSON_OBJECT.format(column="error"), name="ck_asset_operations_error_object"),
        Index("ix_asset_operations_created", "created_at_utc", "id"),
        Index("ix_asset_operations_status_created", "status", "created_at_utc", "id"),
        Index("uq_asset_operations_preview", "caller_scope", "preview_id", unique=True, postgresql_where=column("preview_id").is_not(None)),
    )

    id: Mapped[int] = mapped_column(WholeNumber, primary_key=True)
    kind: Mapped[str] = mapped_column(Text)
    caller_scope: Mapped[str] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(Text)
    request_digest: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    phase: Mapped[str] = mapped_column(Text)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, server_default="0")
    cleanup_pending: Mapped[bool] = mapped_column(Boolean, server_default="0")
    preview_id: Mapped[str | None] = mapped_column(Text)
    target_asset_id: Mapped[int | None] = mapped_column(WholeNumber)
    total: Mapped[int | None] = mapped_column(WholeNumber)
    processed: Mapped[int] = mapped_column(WholeNumber, server_default="0")
    retry_receipts: Mapped[dict[str, object]] = mapped_column(JSONB, server_default="{}")
    receipt: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    error: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))


class AssetOperationItem(Base):
    """Track one member of a media operation."""

    __tablename__ = "asset_operation_items"
    __table_args__ = (
        CheckConstraint("item_index >= 0", name="ck_asset_operation_items_item_index"),
        CheckConstraint("unit_index >= 0", name="ck_asset_operation_items_unit_index"),
        CheckConstraint(
            f"asset_id IS NULL OR (asset_id BETWEEN 1 AND {_MAX_ID})",
            name="ck_asset_operation_items_asset_id",
        ),
        CheckConstraint(
            f"file_id IS NULL OR (file_id BETWEEN 1 AND {_MAX_ID})",
            name="ck_asset_operation_items_file_id",
        ),
        CheckConstraint("trim(stage) <> ''", name="ck_asset_operation_items_stage"),
        CheckConstraint(_JSON_OBJECT.format(column="intent"), name="ck_asset_operation_items_intent_object"),
        CheckConstraint(_JSON_OBJECT.format(column="result"), name="ck_asset_operation_items_result_object"),
        CheckConstraint(_JSON_OBJECT.format(column="error"), name="ck_asset_operation_items_error_object"),
        Index("ix_asset_operation_items_unit", "operation_id", "unit_index"),
    )

    operation_id: Mapped[int] = mapped_column(ForeignKey("asset_operations.id", ondelete="CASCADE"), primary_key=True)
    item_index: Mapped[int] = mapped_column(WholeNumber, primary_key=True)
    unit_index: Mapped[int] = mapped_column(WholeNumber)
    asset_id: Mapped[int | None] = mapped_column(WholeNumber)
    file_id: Mapped[int | None] = mapped_column(WholeNumber)
    stage: Mapped[str] = mapped_column(Text)
    intent: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    result: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    error: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
