"""Transaction isolation, rollback, savepoint, and commit outcome checks."""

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
from astrophoto.database import DatabaseChangeScope, DatabaseTransactionManager


def test_timeout_reaches_both_connection_modes(application_database_endpoint):
    transaction_database_manager = DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=0.125),
    )
    try:
        with transaction_database_manager.open_read_session() as read_database_session:
            assert read_database_session.connection().exec_driver_sql("SHOW lock_timeout").scalar_one() == "125ms"
        with transaction_database_manager.open_write_transaction() as database_write_transaction:
            assert (
                database_write_transaction.database_write_session.connection().exec_driver_sql("SHOW lock_timeout").scalar_one() == "125ms"
            )
    finally:
        transaction_database_manager.close_database_engines()


class TransactionSampleDeclarativeBase(DeclarativeBase):
    """Keep the transaction test table out of the application's schema."""


class TransactionSampleRecord(TransactionSampleDeclarativeBase):
    """Represent a self-referencing row used to verify transaction outcomes."""

    __tablename__ = "records"

    sample_record_identifier: Mapped[int] = mapped_column(primary_key=True)
    parent_sample_record_identifier: Mapped[int | None] = mapped_column(
        ForeignKey(
            "records.sample_record_identifier",
            deferrable=True,
            initially="DEFERRED",
        )
    )


@pytest.fixture(autouse=True)
def transaction_sample_table(create_sample_table):
    """Create the transaction table with minimal application privileges.

    Args:
        create_sample_table: Administrative helper for isolated test tables.
    """
    create_sample_table(
        "records",
        "sample_record_identifier INTEGER PRIMARY KEY, "
        "parent_sample_record_identifier INTEGER, "
        "FOREIGN KEY (parent_sample_record_identifier) "
        "REFERENCES records(sample_record_identifier) "
        "DEFERRABLE INITIALLY DEFERRED",
        ("SELECT", "INSERT"),
    )


def read_sample_record_identifiers(isolated_transaction_manager):
    """Read committed sample record identifiers in ascending order.

    Args:
        isolated_transaction_manager: Transaction manager bound to the test database.
    """
    with isolated_transaction_manager.open_read_session() as read_database_session:
        return read_database_session.scalars(
            select(TransactionSampleRecord.sample_record_identifier).order_by(TransactionSampleRecord.sample_record_identifier)
        ).all()


def test_read_rejects_pending_orm_writes(isolated_transaction_manager):
    with (
        pytest.raises(AstroPhotoError) as application_read_failure,
        isolated_transaction_manager.open_read_session() as read_database_session,
    ):
        read_database_session.add(TransactionSampleRecord(sample_record_identifier=1))
    assert application_read_failure.value.application_error_code is ApplicationErrorCode.DATABASE_READ_ONLY
    assert read_sample_record_identifiers(isolated_transaction_manager) == []


def test_snapshot_survives_concurrent_commit_in_another_worker(isolated_transaction_manager):
    def store_second_sample_record():
        """Commit a second record from a separate worker thread."""
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=2))

    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
    with (
        isolated_transaction_manager.open_read_session() as snapshot_read_session,
        ThreadPoolExecutor(1) as single_worker_executor,
    ):
        assert snapshot_read_session.scalars(select(TransactionSampleRecord.sample_record_identifier)).all() == [1]
        single_worker_executor.submit(store_second_sample_record).result(timeout=5)
        assert snapshot_read_session.scalars(select(TransactionSampleRecord.sample_record_identifier)).all() == [1]
    assert read_sample_record_identifiers(isolated_transaction_manager) == [1, 2]


def test_read_failure_preserves_application_error_and_releases_session(isolated_transaction_manager):
    with (
        pytest.raises(LookupError, match="missing"),
        isolated_transaction_manager.open_read_session() as read_database_session,
    ):
        read_database_session.get(TransactionSampleRecord, 1)
        raise LookupError("missing")
    assert read_sample_record_identifiers(isolated_transaction_manager) == []


def test_writer_lock_precedes_business_code_and_releases_after_exit(isolated_transaction_manager):
    with (
        isolated_transaction_manager.open_write_transaction(),
        pytest.raises(AstroPhotoError) as writer_lock_failure,
        isolated_transaction_manager.open_write_transaction(),
    ):
        pytest.fail("Competing writer entered business code")
    assert writer_lock_failure.value.application_error_code is ApplicationErrorCode.DATABASE_BUSY
    assert writer_lock_failure.value.failure_diagnostic_evidence.failure_observation_stage == "begin_write"
    assert writer_lock_failure.value.failure_diagnostic_evidence.observed_failure_facts["sqlstate"] == "55P03"
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
    assert read_sample_record_identifiers(isolated_transaction_manager) == [1]


def test_business_failure_rolls_back_flushed_and_bulk_writes(isolated_transaction_manager, committed_change_scopes):
    with (
        pytest.raises(ValueError, match="rejected"),
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
        database_write_transaction.database_write_session.flush()
        database_write_transaction.database_write_session.execute(
            TransactionSampleRecord.__table__.insert(),
            {"sample_record_identifier": 2, "parent_sample_record_identifier": 1},
        )
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        assert read_sample_record_identifiers(isolated_transaction_manager) == []
        raise ValueError("rejected")
    assert read_sample_record_identifiers(isolated_transaction_manager) == []
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=3))
    assert read_sample_record_identifiers(isolated_transaction_manager) == [3]
    assert committed_change_scopes == []


def test_final_flush_failure_is_not_an_uncertain_commit(isolated_transaction_manager, committed_change_scopes):
    with pytest.raises(IntegrityError), isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add_all(
            [
                TransactionSampleRecord(sample_record_identifier=1),
                TransactionSampleRecord(sample_record_identifier=1),
            ]
        )
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
    assert read_sample_record_identifiers(isolated_transaction_manager) == []
    assert committed_change_scopes == []


def test_deferred_constraint_rejects_commit_and_releases_lock(isolated_transaction_manager, committed_change_scopes):
    with (
        pytest.raises(IntegrityError) as deferred_constraint_failure,
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        database_write_transaction.database_write_session.add(
            TransactionSampleRecord(
                sample_record_identifier=1,
                parent_sample_record_identifier=2,
            )
        )
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        database_write_transaction.database_write_session.flush()
        assert database_write_transaction.database_write_session.scalar(select(TransactionSampleRecord.sample_record_identifier)) == 1
    assert deferred_constraint_failure.value.orig.sqlstate == "23503"
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=2))
    assert read_sample_record_identifiers(isolated_transaction_manager) == [2]
    assert committed_change_scopes == []


def test_commit_failure_after_driver_rollback_reports_database_busy(isolated_transaction_manager, monkeypatch):
    def rollback_then_raise_lock_error(write_transaction_connection):
        """Roll back the write before raising a lock error during commit.

        Args:
            write_transaction_connection: Driver connection passed to commit.
        """
        write_transaction_connection.rollback()
        raise psycopg.errors.LockNotAvailable("busy")

    with (
        pytest.raises(AstroPhotoError) as commit_rejection_failure,
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        monkeypatch.setattr(
            database_write_transaction.database_write_session.get_bind().dialect,
            "do_commit",
            rollback_then_raise_lock_error,
        )
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
    assert commit_rejection_failure.value.application_error_code is ApplicationErrorCode.DATABASE_BUSY
    assert commit_rejection_failure.value.failure_diagnostic_evidence.failure_observation_stage == "commit_database"
    assert read_sample_record_identifiers(isolated_transaction_manager) == []


def test_lost_commit_receipt_keeps_lookup_key_and_never_replays(
    isolated_transaction_manager,
    monkeypatch,
    committed_change_scopes,
):
    commit_attempt_names = []

    def commit_then_lose_receipt(write_transaction_connection):
        """Commit successfully and then lose the database acknowledgement.

        Args:
            write_transaction_connection: Driver connection passed to commit.
        """
        commit_attempt_names.append("commit")
        write_transaction_connection.commit()
        raise psycopg.OperationalError("lost receipt")

    with (
        pytest.raises(WriteUnconfirmedError) as unconfirmed_commit_failure,
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        monkeypatch.setattr(
            database_write_transaction.database_write_session.get_bind().dialect,
            "do_commit",
            commit_then_lose_receipt,
        )
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
        database_write_transaction.write_receipt_reference = {"record_id": 1}
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
    assert unconfirmed_commit_failure.value.public_error_details == {"record_id": 1}
    assert unconfirmed_commit_failure.value.failure_diagnostic_evidence.failure_reason_code == "commit_outcome_unknown"
    assert commit_attempt_names == ["commit"]
    assert read_sample_record_identifiers(isolated_transaction_manager) == [1]
    assert committed_change_scopes == []


def test_disconnected_driver_cannot_prove_the_commit_outcome(isolated_transaction_manager, monkeypatch):
    def close_database_connection_during_commit(write_transaction_connection):
        """Close the driver connection before the commit acknowledgement.

        Args:
            write_transaction_connection: Driver connection passed to commit.
        """
        write_transaction_connection.driver_connection.close()
        raise psycopg.ProgrammingError("Cannot operate on a closed database.")

    with (
        pytest.raises(WriteUnconfirmedError) as disconnected_commit_failure,
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        monkeypatch.setattr(
            database_write_transaction.database_write_session.get_bind().dialect,
            "do_commit",
            close_database_connection_during_commit,
        )
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
    assert disconnected_commit_failure.value.failure_diagnostic_evidence.failure_observation_stage == "commit_database"
    assert disconnected_commit_failure.value.public_error_details is None
    assert read_sample_record_identifiers(isolated_transaction_manager) == []


def test_savepoint_rejection_keeps_outer_changes(isolated_transaction_manager):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
        database_write_transaction.database_write_session.flush()
        with pytest.raises(IntegrityError), database_write_transaction.database_write_session.begin_nested():
            database_write_transaction.database_write_session.add_all(
                [
                    TransactionSampleRecord(sample_record_identifier=2),
                    TransactionSampleRecord(sample_record_identifier=2),
                ]
            )
        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=3))
    assert read_sample_record_identifiers(isolated_transaction_manager) == [1, 3]


def test_outer_cancellation_rolls_back_released_savepoint(isolated_transaction_manager, committed_change_scopes):
    with (
        pytest.raises(asyncio.CancelledError),
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        with database_write_transaction.database_write_session.begin_nested():
            database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
        database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        raise asyncio.CancelledError
    assert read_sample_record_identifiers(isolated_transaction_manager) == []
    assert committed_change_scopes == []
    with isolated_transaction_manager.open_write_transaction() as subsequent_write_transaction:
        subsequent_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=2))
    assert read_sample_record_identifiers(isolated_transaction_manager) == [2]


def test_failure_flushing_outer_work_cannot_be_ignored_as_nested_failure(isolated_transaction_manager):
    with pytest.raises(IntegrityError), isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.add_all(
            [
                TransactionSampleRecord(sample_record_identifier=1),
                TransactionSampleRecord(sample_record_identifier=1),
            ]
        )
        with database_write_transaction.database_write_session.begin_nested():
            pytest.fail("Invalid outer changes reached the savepoint")
    assert read_sample_record_identifiers(isolated_transaction_manager) == []


def test_caught_pre_savepoint_failure_is_not_an_unknown_commit(
    isolated_transaction_manager,
    committed_change_scopes,
    monkeypatch,
):
    with (
        monkeypatch.context() as scoped_monkeypatch_context,
        pytest.raises(PendingRollbackError),
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        scoped_monkeypatch_context.setattr(
            database_write_transaction.database_write_session.get_bind().dialect,
            "do_commit",
            lambda *_: pytest.fail("Unexpected COMMIT"),
        )
        database_write_transaction.database_write_session.add_all(
            [
                TransactionSampleRecord(sample_record_identifier=1),
                TransactionSampleRecord(sample_record_identifier=1),
            ]
        )
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        with pytest.raises(IntegrityError), database_write_transaction.database_write_session.begin_nested():
            pytest.fail("Outer flush should have failed")
    assert read_sample_record_identifiers(isolated_transaction_manager) == []
    assert committed_change_scopes == []
    with isolated_transaction_manager.open_write_transaction() as subsequent_write_transaction:
        subsequent_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=2))
    assert read_sample_record_identifiers(isolated_transaction_manager) == [2]


def test_rollback_failure_still_releases_write_connection(
    isolated_transaction_manager,
    committed_change_scopes,
    monkeypatch,
):
    with (
        pytest.raises(ValueError, match="rejected") as application_business_failure,
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        write_transaction_connection = database_write_transaction.database_write_session.connection()
        database_dialect_adapter = write_transaction_connection.dialect
        original_rollback_method = database_dialect_adapter.do_rollback

        def rollback_once_with_failure(database_driver_connection):
            """Fail one rollback attempt and restore the original adapter method.

            Args:
                database_driver_connection: Driver connection passed to rollback.
            """
            monkeypatch.setattr(database_dialect_adapter, "do_rollback", original_rollback_method)
            raise psycopg.OperationalError("rollback failed")

        database_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=1))
        database_write_transaction.database_write_session.flush()
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        monkeypatch.setattr(database_dialect_adapter, "do_rollback", rollback_once_with_failure)
        raise ValueError("rejected")
    try:
        assert write_transaction_connection.closed
        assert "OperationalError" in application_business_failure.value.__notes__[0]
        assert committed_change_scopes == []
        with isolated_transaction_manager.open_write_transaction() as subsequent_write_transaction:
            subsequent_write_transaction.database_write_session.add(TransactionSampleRecord(sample_record_identifier=2))
        assert read_sample_record_identifiers(isolated_transaction_manager) == [2]
    finally:
        write_transaction_connection.close()


def test_cleanup_error_does_not_replace_original_failure(isolated_transaction_manager, monkeypatch):
    with (
        pytest.raises(ValueError, match="business error") as original_business_failure,
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        session_close_method = database_write_transaction.database_write_session.close

        def close_session_with_failure():
            """Close the write session and then raise a cleanup error."""
            session_close_method()
            raise OSError("cleanup error")

        monkeypatch.setattr(database_write_transaction.database_write_session, "close", close_session_with_failure)
        raise ValueError("business error")
    assert "OSError" in original_business_failure.value.__notes__[0]
