"""SQL operations common to versioned optical records. The caller owns the transaction."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import update

from ..core.errors import FailureEvidence, StorageError


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def insert_record(session, model, values):
    moment = now()
    record = model(**values, id=str(uuid4()), created_at_utc=moment, updated_at_utc=moment)
    session.add(record)
    session.flush()
    return record


def revise_record(session, record, conflict_code, stage, **changes):
    model = type(record)
    version = record.row_version
    result = session.execute(
        update(model).where(model.id == record.id, model.row_version == version)
        .values(**changes, row_version=version + 1, updated_at_utc=now())
    )
    if result.rowcount != 1:
        raise StorageError(conflict_code, diagnostic=FailureEvidence(stage, "revision_mismatch"))
    session.refresh(record)
