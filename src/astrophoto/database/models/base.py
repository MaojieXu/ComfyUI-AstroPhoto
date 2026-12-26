"""Declarative mapping and UTC timestamps for mutable records."""

from datetime import UTC, datetime

from sqlalchemy import BigInteger, Text
from sqlalchemy.engine.default import DefaultExecutionContext
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class DatabaseMappingBase(DeclarativeBase):
    """Map integer columns to PostgreSQL big integers."""

    type_annotation_map = {int: BigInteger}


def generate_record_timestamp_utc() -> str:
    """Generate a sortable UTC timestamp with fixed microsecond precision."""
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _copy_creation_timestamp(insert_default_context: DefaultExecutionContext) -> str:
    """Reuse each row's creation instant, including for bulk inserts.

    Args:
        insert_default_context: Current SQLAlchemy parameter set.

    Returns:
        The exact creation timestamp assigned to this row.
    """
    return insert_default_context.get_current_parameters()["created_at_utc"]


class RecordTimestampMixin:
    """Keep creation time stable while recording the last ORM update."""

    created_at_utc: Mapped[str] = mapped_column(Text, default=generate_record_timestamp_utc)
    updated_at_utc: Mapped[str] = mapped_column(Text, default=_copy_creation_timestamp, onupdate=generate_record_timestamp_utc)
