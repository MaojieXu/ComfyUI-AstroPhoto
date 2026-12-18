from datetime import UTC, datetime

import pytest
from sqlalchemy import URL, create_engine, insert, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from astrophoto_new.database.models import TimestampMixin, base


class SampleBase(DeclarativeBase):
    """Keep the test table out of the application's schema."""


class Record(TimestampMixin, SampleBase):
    __tablename__ = "records"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


@pytest.fixture
def engine(tmp_path):
    db = create_engine(URL.create("sqlite", database=str(tmp_path / "timestamps.db")))
    try:
        SampleBase.metadata.create_all(db)
        yield db
    finally:
        db.dispose()


@pytest.fixture
def clock(monkeypatch):
    class ControlledTime(datetime):
        instant = datetime(2026, 1, 1, tzinfo=UTC)

        @classmethod
        def now(cls, tz):
            return cls.instant.astimezone(tz)

    monkeypatch.setattr(base, "datetime", ControlledTime)
    return ControlledTime


def test_orm_update_preserves_fixed_precision_utc_creation_time(engine, clock):
    with Session(engine) as session, session.begin():
        record = Record(id=1, name="original")
        session.add(record)
        session.flush()
        assert record.created_at_utc == record.updated_at_utc == "2026-01-01T00:00:00.000000Z"
        clock.instant = clock.instant.replace(microsecond=123456)
        record.name = "edited"

    with Session(engine) as session:
        saved = session.get(Record, 1)
        assert saved.created_at_utc == "2026-01-01T00:00:00.000000Z"
        assert saved.updated_at_utc == "2026-01-01T00:00:00.123456Z"


def test_bulk_update_only_touches_matching_rows_and_keeps_each_creation_time(engine, clock):
    stamps = ["2026-01-01T00:00:00.000001Z", "2026-01-01T00:00:00.000002Z", "2026-01-01T00:00:00.000003Z"]
    with Session(engine) as session, session.begin():
        session.execute(insert(Record), [{"id": i, "name": "original", "created_at_utc": stamp} for i, stamp in enumerate(stamps)])
        clock.instant = clock.instant.replace(day=2)
        session.execute(update(Record).where(Record.id < 2).values(name="edited"))

    with Session(engine) as session:
        rows = session.scalars(select(Record).order_by(Record.id)).all()
        assert [row.created_at_utc for row in rows] == stamps
        assert [row.updated_at_utc for row in rows] == ["2026-01-02T00:00:00.000000Z"] * 2 + [stamps[2]]
