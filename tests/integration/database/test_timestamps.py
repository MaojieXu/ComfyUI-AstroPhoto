"""Timestamp defaults and UTC precision on a real PostgreSQL table."""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from astrophoto.database.models import RecordTimestampMixin, base


class TimestampSampleDeclarativeBase(DeclarativeBase):
    """Keep the timestamp test table out of the application's schema."""


class TimestampSampleRecord(RecordTimestampMixin, TimestampSampleDeclarativeBase):
    """Persist one timestamped row with a caller-assigned identifier."""

    __tablename__ = "records"

    sample_record_identifier: Mapped[int] = mapped_column(primary_key=True)
    record_display_name: Mapped[str]


@pytest.fixture(autouse=True)
def timestamp_sample_table(create_sample_table):
    """Create the timestamp table with minimal application privileges.

    Args:
        create_sample_table: Administrative helper for isolated test tables.
    """
    create_sample_table(
        "records",
        "sample_record_identifier INTEGER PRIMARY KEY, "
        "record_display_name TEXT NOT NULL, "
        "created_at_utc TEXT NOT NULL, "
        "updated_at_utc TEXT NOT NULL",
        ("SELECT", "INSERT", "UPDATE"),
    )


@pytest.fixture
def controlled_utc_clock(monkeypatch):
    """Provide a controllable UTC clock for timestamp default checks.

    Args:
        monkeypatch: Pytest fixture restoring the patched datetime provider.
    """
    controlled_utc_provider = Mock()
    controlled_utc_provider.now.return_value = datetime(2026, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(base, "datetime", controlled_utc_provider)
    return controlled_utc_provider


def test_orm_update_preserves_fixed_precision_utc_creation_time(application_database_engine, controlled_utc_clock):
    with (
        Session(application_database_engine) as record_database_session,
        record_database_session.begin(),
    ):
        timestamp_sample_record = TimestampSampleRecord(
            sample_record_identifier=1,
            record_display_name="original",
        )
        record_database_session.add(timestamp_sample_record)
        record_database_session.flush()
        assert timestamp_sample_record.created_at_utc == timestamp_sample_record.updated_at_utc == "2026-01-01T00:00:00.000000Z"
        controlled_utc_clock.now.return_value = controlled_utc_clock.now.return_value.replace(microsecond=123456)
        timestamp_sample_record.record_display_name = "edited"

    with Session(application_database_engine) as record_database_session:
        reopened_sample_record = record_database_session.get(TimestampSampleRecord, 1)
        assert reopened_sample_record.created_at_utc == "2026-01-01T00:00:00.000000Z"
        assert reopened_sample_record.updated_at_utc == "2026-01-01T00:00:00.123456Z"


def test_bulk_update_only_touches_matching_rows_and_keeps_each_creation_time(application_database_engine, controlled_utc_clock):
    record_creation_stamps = [
        "2026-01-01T00:00:00.000001Z",
        "2026-01-01T00:00:00.000002Z",
        "2026-01-01T00:00:00.000003Z",
    ]
    with (
        Session(application_database_engine) as record_database_session,
        record_database_session.begin(),
    ):
        record_database_session.execute(
            insert(TimestampSampleRecord),
            [
                {
                    "sample_record_identifier": record_position_number,
                    "record_display_name": "original",
                    "created_at_utc": record_creation_stamp,
                }
                for record_position_number, record_creation_stamp in enumerate(record_creation_stamps)
            ],
        )
        controlled_utc_clock.now.return_value = controlled_utc_clock.now.return_value.replace(day=2)
        record_database_session.execute(
            update(TimestampSampleRecord).where(TimestampSampleRecord.sample_record_identifier < 2).values(record_display_name="edited")
        )

    with Session(application_database_engine) as record_database_session:
        ordered_sample_records = list(
            record_database_session.scalars(select(TimestampSampleRecord).order_by(TimestampSampleRecord.sample_record_identifier))
        )
        assert [sample_record_row.created_at_utc for sample_record_row in ordered_sample_records] == record_creation_stamps
        assert [sample_record_row.updated_at_utc for sample_record_row in ordered_sample_records] == [
            "2026-01-02T00:00:00.000000Z",
            "2026-01-02T00:00:00.000000Z",
            record_creation_stamps[2],
        ]
