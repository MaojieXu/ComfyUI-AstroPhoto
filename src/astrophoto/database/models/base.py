"""Declarative mapping and UTC timestamps for mutable records."""

from datetime import UTC, datetime

from sqlalchemy import BigInteger, Text, TypeDecorator
from sqlalchemy.engine.default import DefaultExecutionContext
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class WholeNumber(TypeDecorator[int]):
    """Prevent PostgreSQL assignment casts from rounding fractional integers."""

    impl = BigInteger
    cache_ok = True

    def process_bind_param(self, value, dialect):
        """Reject fractions before the server can coerce them to a valid count."""
        if value is not None and (not isinstance(value, int) or isinstance(value, bool)):
            raise ValueError("Expected an integer")
        return value


class Base(DeclarativeBase):
    """Map integer columns to strict PostgreSQL whole numbers."""

    type_annotation_map = {int: WholeNumber}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _initial_update(context: DefaultExecutionContext) -> str:
    # Reuse the row's creation instant, including for executemany inserts.
    return context.get_current_parameters()["created_at_utc"]


class TimestampMixin:
    created_at_utc: Mapped[str] = mapped_column(Text, default=_utc_now)
    updated_at_utc: Mapped[str] = mapped_column(Text, default=_initial_update, onupdate=_utc_now)
