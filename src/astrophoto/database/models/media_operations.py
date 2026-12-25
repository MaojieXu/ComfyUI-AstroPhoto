"""Durable media operation receipts and their per-input progress rows."""

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, column
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...domain.operations import MEDIA_OPERATION_KINDS, OPERATION_CALLER_SCOPES, OPERATION_PHASE_KINDS, OPERATION_STATUS_KINDS
from .base import DatabaseMappingBase, RecordTimestampMixin

_MAX_OPERATION_REFERENCE_ID = 9_007_199_254_740_991
_NULLABLE_JSON_OBJECT_CHECK = "{column} IS NULL OR (jsonb_typeof({column}) = 'object')"


class MediaOperationRecord(RecordTimestampMixin, DatabaseMappingBase):
    """Track publication or cleanup of a media operation."""

    __tablename__ = "asset_operations"
    __table_args__ = (
        UniqueConstraint(
            "media_operation_caller_scope",
            "media_operation_kind",
            "media_operation_idempotency_key",
            name="uq_asset_operations_idempotency",
        ),
        CheckConstraint("media_operation_id BETWEEN 1 AND 9007199254740991", name="ck_asset_operations_safe_id"),
        CheckConstraint(column("media_operation_kind").in_(MEDIA_OPERATION_KINDS), name="ck_asset_operations_kind"),
        CheckConstraint(column("media_operation_caller_scope").in_(OPERATION_CALLER_SCOPES), name="ck_asset_operations_caller_scope"),
        CheckConstraint(column("media_operation_status").in_(OPERATION_STATUS_KINDS), name="ck_asset_operations_status"),
        CheckConstraint(column("media_operation_phase").in_(OPERATION_PHASE_KINDS), name="ck_asset_operations_phase"),
        CheckConstraint("trim(media_operation_idempotency_key) <> ''", name="ck_asset_operations_key"),
        CheckConstraint("media_operation_request_digest ~ '^[0-9a-f]{64}$'", name="ck_asset_operations_digest"),
        CheckConstraint("media_operation_preview_id IS NULL OR trim(media_operation_preview_id) <> ''", name="ck_asset_operations_preview"),
        CheckConstraint(
            f"target_asset_id IS NULL OR (target_asset_id BETWEEN 1 AND {_MAX_OPERATION_REFERENCE_ID})",
            name="ck_asset_operations_asset_id",
        ),
        CheckConstraint("total_item_count IS NULL OR (total_item_count >= 0)", name="ck_asset_operations_total"),
        CheckConstraint("processed_item_count >= 0", name="ck_asset_operations_processed"),
        CheckConstraint("total_item_count IS NULL OR processed_item_count <= total_item_count", name="ck_asset_operations_progress"),
        CheckConstraint(
            _NULLABLE_JSON_OBJECT_CHECK.format(column="media_operation_retry_receipts"), name="ck_asset_operations_retry_object"
        ),
        CheckConstraint(_NULLABLE_JSON_OBJECT_CHECK.format(column="media_operation_receipt"), name="ck_asset_operations_receipt_object"),
        CheckConstraint(_NULLABLE_JSON_OBJECT_CHECK.format(column="media_operation_error"), name="ck_asset_operations_error_object"),
        Index("ix_asset_operations_created", "created_at_utc", "media_operation_id"),
        Index("ix_asset_operations_status_created", "media_operation_status", "created_at_utc", "media_operation_id"),
        Index(
            "uq_asset_operations_preview",
            "media_operation_caller_scope",
            "media_operation_preview_id",
            unique=True,
            postgresql_where=column("media_operation_preview_id").is_not(None),
        ),
    )

    media_operation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    media_operation_kind: Mapped[str] = mapped_column(Text)
    media_operation_caller_scope: Mapped[str] = mapped_column(Text)
    media_operation_idempotency_key: Mapped[str] = mapped_column(Text)
    media_operation_request_digest: Mapped[str] = mapped_column(Text)
    media_operation_status: Mapped[str] = mapped_column(Text)
    media_operation_phase: Mapped[str] = mapped_column(Text)
    is_cancellation_requested: Mapped[bool] = mapped_column(Boolean, server_default="0")
    is_cleanup_pending: Mapped[bool] = mapped_column(Boolean, server_default="0")
    media_operation_preview_id: Mapped[str | None] = mapped_column(Text)
    target_asset_id: Mapped[int | None] = mapped_column(BigInteger)
    total_item_count: Mapped[int | None] = mapped_column(BigInteger)
    processed_item_count: Mapped[int] = mapped_column(BigInteger, server_default="0")
    media_operation_retry_receipts: Mapped[dict[str, object]] = mapped_column(JSONB, server_default="{}")
    media_operation_receipt: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    media_operation_error: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))


class MediaOperationItemRecord(DatabaseMappingBase):
    """Track one member of a media operation."""

    __tablename__ = "asset_operation_items"
    __table_args__ = (
        CheckConstraint("operation_item_index >= 0", name="ck_asset_operation_items_item_index"),
        CheckConstraint("operation_unit_index >= 0", name="ck_asset_operation_items_unit_index"),
        CheckConstraint(
            f"media_asset_id IS NULL OR (media_asset_id BETWEEN 1 AND {_MAX_OPERATION_REFERENCE_ID})",
            name="ck_asset_operation_items_asset_id",
        ),
        CheckConstraint(
            f"managed_file_id IS NULL OR (managed_file_id BETWEEN 1 AND {_MAX_OPERATION_REFERENCE_ID})",
            name="ck_asset_operation_items_file_id",
        ),
        CheckConstraint("trim(media_operation_item_stage) <> ''", name="ck_asset_operation_items_stage"),
        CheckConstraint(
            _NULLABLE_JSON_OBJECT_CHECK.format(column="media_operation_item_intent"), name="ck_asset_operation_items_intent_object"
        ),
        CheckConstraint(_NULLABLE_JSON_OBJECT_CHECK.format(column="operation_item_receipt"), name="ck_asset_operation_items_result_object"),
        CheckConstraint(
            _NULLABLE_JSON_OBJECT_CHECK.format(column="media_operation_item_error"), name="ck_asset_operation_items_error_object"
        ),
        Index("ix_asset_operation_items_unit", "media_operation_id", "operation_unit_index"),
    )

    media_operation_id: Mapped[int] = mapped_column(ForeignKey("asset_operations.media_operation_id", ondelete="CASCADE"), primary_key=True)
    operation_item_index: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    operation_unit_index: Mapped[int] = mapped_column(BigInteger)
    media_asset_id: Mapped[int | None] = mapped_column(BigInteger)
    managed_file_id: Mapped[int | None] = mapped_column(BigInteger)
    media_operation_item_stage: Mapped[str] = mapped_column(Text)
    media_operation_item_intent: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    operation_item_receipt: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    media_operation_item_error: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
