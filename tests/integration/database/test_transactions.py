import asyncio
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from sqlalchemy import ForeignKey, select
from sqlalchemy.exc import IntegrityError, PendingRollbackError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from astrophoto.database import ChangeScope, Database


def test_timeout_reaches_both_connection_modes(database_path):
    db = Database(database_path, instance_id="first", settings=RuntimeDatabaseSettings(lock_timeout_seconds=0.125))
    try:
        with db.read() as session:
            assert session.connection().exec_driver_sql("SHOW lock_timeout").scalar_one() == "125ms"
        with db.write() as tx:
            assert tx.session.connection().exec_driver_sql("SHOW lock_timeout").scalar_one() == "125ms"
    finally:
        db.close()


class SampleBase(DeclarativeBase):
    pass


class Record(SampleBase):
    __tablename__ = "records"

    id: Mapped[int] = mapped_column(primary_key=True)
    parent: Mapped[int | None] = mapped_column(ForeignKey("records.id", deferrable=True, initially="DEFERRED"))


@pytest.fixture(autouse=True)
def records(engine):
    SampleBase.metadata.create_all(engine)


def ids(database):
    with database.read() as session:
        return session.scalars(select(Record.id).order_by(Record.id)).all()


def test_read_rejects_pending_orm_writes(database):
    with pytest.raises(AstroPhotoError) as caught, database.read() as session:
        session.add(Record(id=1))
    assert caught.value.code is ApplicationErrorCode.DATABASE_READ_ONLY
    assert ids(database) == []


def test_snapshot_survives_concurrent_commit_in_another_worker(database):
    def insert():
        with database.write() as tx:
            tx.session.add(Record(id=2))

    with database.write() as tx:
        tx.session.add(Record(id=1))
    with database.read() as reader, ThreadPoolExecutor(1) as pool:
        assert reader.scalars(select(Record.id)).all() == [1]
        pool.submit(insert).result(timeout=5)
        assert reader.scalars(select(Record.id)).all() == [1]
    assert ids(database) == [1, 2]


def test_read_failure_preserves_application_error_and_releases_session(database):
    with pytest.raises(LookupError, match="missing"), database.read() as session:
        session.get(Record, 1)
        raise LookupError("missing")
    assert ids(database) == []


def test_writer_lock_precedes_business_code_and_releases_after_exit(database):
    with database.write(), pytest.raises(AstroPhotoError) as caught, database.write():
        pytest.fail("Competing writer entered business code")
    assert caught.value.code is ApplicationErrorCode.DATABASE_BUSY
    assert caught.value.diagnostic.stage == "begin_write"
    assert caught.value.diagnostic.observed["sqlstate"] == "55P03"
    with database.write() as tx:
        tx.session.add(Record(id=1))
    assert ids(database) == [1]


def test_business_failure_rolls_back_flushed_and_bulk_writes(database, notifications):
    with pytest.raises(ValueError, match="rejected"), database.write() as tx:
        tx.session.add(Record(id=1))
        tx.session.flush()
        tx.session.execute(Record.__table__.insert(), {"id": 2, "parent": 1})
        tx.changed(ChangeScope.LIBRARY)
        assert ids(database) == []
        raise ValueError("rejected")
    assert ids(database) == []
    with database.write() as tx:
        tx.session.add(Record(id=3))
    assert ids(database) == [3]
    assert notifications == []


def test_final_flush_failure_is_not_an_uncertain_commit(database, notifications):
    with pytest.raises(IntegrityError), database.write() as tx:
        tx.session.add_all([Record(id=1), Record(id=1)])
        tx.changed(ChangeScope.LIBRARY)
    assert ids(database) == []
    assert notifications == []


def test_deferred_constraint_rejects_commit_and_releases_lock(database, notifications):
    with pytest.raises(IntegrityError) as caught, database.write() as tx:
        tx.session.add(Record(id=1, parent=2))
        tx.changed(ChangeScope.LIBRARY)
        tx.session.flush()
        assert tx.session.scalar(select(Record.id)) == 1
    assert caught.value.orig.sqlstate == "23503"
    with database.write() as tx:
        tx.session.add(Record(id=2))
    assert ids(database) == [2]
    assert notifications == []


def test_driver_rejects_commit_while_transaction_is_still_open(database, monkeypatch):
    def reject(connection):
        """Reject the commit before the transaction completes."""
        connection.rollback()
        raise psycopg.errors.LockNotAvailable("busy")

    with pytest.raises(AstroPhotoError) as caught, database.write() as tx:
        monkeypatch.setattr(tx.session.get_bind().dialect, "do_commit", reject)
        tx.session.add(Record(id=1))
    assert caught.value.code is ApplicationErrorCode.DATABASE_BUSY
    assert caught.value.diagnostic.stage == "commit_database"
    assert ids(database) == []


def test_lost_commit_receipt_keeps_lookup_key_and_never_replays(database, monkeypatch, notifications):
    attempts = []

    def lose_receipt(connection):
        """Lose the response after the commit has completed."""
        attempts.append("commit")
        connection.commit()
        raise psycopg.OperationalError("lost receipt")

    with pytest.raises(WriteUnconfirmedError) as caught, database.write() as tx:
        monkeypatch.setattr(tx.session.get_bind().dialect, "do_commit", lose_receipt)
        tx.session.add(Record(id=1))
        tx.reference = {"record_id": 1}
        tx.changed(ChangeScope.LIBRARY)
    assert caught.value.details == {"record_id": 1}
    assert caught.value.diagnostic.reason_code == "commit_outcome_unknown"
    assert attempts == ["commit"]
    assert ids(database) == [1]
    assert notifications == []


def test_disconnected_driver_cannot_prove_the_commit_outcome(database, monkeypatch):
    def disconnect(connection):
        """Simulate a disconnected driver at commit."""
        connection.driver_connection.close()
        raise psycopg.ProgrammingError("Cannot operate on a closed database.")

    with pytest.raises(WriteUnconfirmedError) as caught, database.write() as tx:
        monkeypatch.setattr(tx.session.get_bind().dialect, "do_commit", disconnect)
        tx.session.add(Record(id=1))
    assert caught.value.diagnostic.stage == "commit_database"
    assert caught.value.details is None
    assert ids(database) == []


def test_savepoint_rejection_keeps_outer_changes(database):
    with database.write() as tx:
        tx.session.add(Record(id=1))
        tx.session.flush()
        with pytest.raises(IntegrityError), tx.session.begin_nested():
            tx.session.add_all([Record(id=2), Record(id=2)])
        tx.session.add(Record(id=3))
    assert ids(database) == [1, 3]


def test_outer_cancellation_rolls_back_released_savepoint(database, notifications):
    with pytest.raises(asyncio.CancelledError), database.write() as tx:
        with tx.session.begin_nested():
            tx.session.add(Record(id=1))
        tx.changed(ChangeScope.EQUIPMENT)
        raise asyncio.CancelledError
    assert ids(database) == []
    assert notifications == []
    with database.write() as next_tx:
        next_tx.session.add(Record(id=2))
    assert ids(database) == [2]


def test_failure_flushing_outer_work_cannot_be_ignored_as_nested_failure(database):
    with pytest.raises(IntegrityError), database.write() as tx:
        tx.session.add_all([Record(id=1), Record(id=1)])
        with tx.session.begin_nested():
            pytest.fail("Invalid outer changes reached the savepoint")
    assert ids(database) == []


def test_caught_pre_savepoint_failure_is_not_an_unknown_commit(database, notifications, monkeypatch):
    with monkeypatch.context() as patch, pytest.raises(PendingRollbackError), database.write() as tx:
        patch.setattr(tx.session.get_bind().dialect, "do_commit", lambda connection: pytest.fail("Unexpected COMMIT"))
        tx.session.add_all([Record(id=1), Record(id=1)])
        tx.changed(ChangeScope.LIBRARY)
        with pytest.raises(IntegrityError), tx.session.begin_nested():
            pytest.fail("Outer flush should have failed")
    assert ids(database) == []
    assert notifications == []
    with database.write() as next_tx:
        next_tx.session.add(Record(id=2))
    assert ids(database) == [2]


def test_rollback_failure_still_releases_write_connection(database, notifications, monkeypatch):
    with pytest.raises(ValueError, match="rejected") as caught, database.write() as tx:
        connection = tx.session.connection()
        dialect = connection.dialect
        rollback = dialect.do_rollback

        def reject_once(driver):
            """Fail once to exercise rollback cleanup."""
            monkeypatch.setattr(dialect, "do_rollback", rollback)
            raise psycopg.OperationalError("rollback failed")

        tx.session.add(Record(id=1))
        tx.session.flush()
        tx.changed(ChangeScope.LIBRARY)
        monkeypatch.setattr(dialect, "do_rollback", reject_once)
        raise ValueError("rejected")
    try:
        assert connection.closed
        assert "OperationalError" in caught.value.__notes__[0]
        assert notifications == []
        with database.write() as next_tx:
            next_tx.session.add(Record(id=2))
        assert ids(database) == [2]
    finally:
        connection.close()


def test_cleanup_error_does_not_replace_original_failure(database, monkeypatch):
    with pytest.raises(ValueError, match="business error") as caught, database.write() as tx:
        close = tx.session.close

        def failing_close():
            close()
            raise OSError("cleanup error")

        monkeypatch.setattr(tx.session, "close", failing_close)
        raise ValueError("business error")
    assert "OSError" in caught.value.__notes__[0]
