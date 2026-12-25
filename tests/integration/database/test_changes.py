"""Committed change notifications and post-commit diagnostic boundaries."""

import json
from contextlib import closing
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from tests.support.logging import read_session_snapshot

from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.database import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.database.connection import transactions as database_transaction_module


@pytest.fixture(autouse=True)
def sample_change_table(create_sample_table):
    """Create the change log table with explicit application privileges.

    Args:
        create_sample_table: Administrative helper for isolated test tables.
    """
    create_sample_table("changes", "id INTEGER PRIMARY KEY", ("SELECT", "INSERT", "DELETE"))


def test_callback_reads_committed_rows_after_session_close(application_database_endpoint, monkeypatch):
    observed_change_records = []
    is_session_closed = False

    def record_committed_notification(committed_change_scope):
        """Record callback facts after the database session is closed.

        Args:
            committed_change_scope: Scope delivered after transaction commit.
        """
        with transaction_database_manager.open_read_session() as read_database_session:
            observed_change_records.append(
                (
                    committed_change_scope,
                    is_session_closed,
                    read_database_session.scalar(text("SELECT count(*) FROM changes")),
                )
            )

    with DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_change_listener=record_committed_notification,
    ) as transaction_database_manager:
        with transaction_database_manager.open_write_transaction() as database_write_transaction:
            session_close_method = database_write_transaction.database_write_session.close

            def close_tracked_session():
                """Close the write session and mark the observed completion."""
                nonlocal is_session_closed
                session_close_method()
                is_session_closed = True

            monkeypatch.setattr(database_write_transaction.database_write_session, "close", close_tracked_session)
            database_write_transaction.database_write_session.execute(text("INSERT INTO changes VALUES (1)"))
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
            assert observed_change_records == []
    assert observed_change_records == [(DatabaseChangeScope.LIBRARY, True, 1)]


def test_changes_are_explicit_and_coalesced_per_scope_per_transaction(isolated_transaction_manager, committed_change_scopes):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.execute(text("INSERT INTO changes VALUES (1), (2)"))
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
    assert len(committed_change_scopes) == 2
    assert set(committed_change_scopes) == {DatabaseChangeScope.EQUIPMENT, DatabaseChangeScope.LIBRARY}
    committed_change_scopes.clear()
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.execute(text("DELETE FROM changes WHERE id=99"))
    assert committed_change_scopes == []
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.execute(text("DELETE FROM changes"))
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]


def test_savepoint_cannot_leak_changes_into_outer_commit(isolated_transaction_manager, committed_change_scopes):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_transaction.database_write_session.execute(text("INSERT INTO changes VALUES (1)"))
        database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        with (
            pytest.raises(RuntimeError, match="savepoint"),
            database_write_transaction.database_write_session.begin_nested(),
        ):
            database_write_transaction.database_write_session.execute(text("INSERT INTO changes VALUES (2)"))
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        assert committed_change_scopes == []
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    with isolated_transaction_manager.open_read_session() as read_database_session:
        assert read_database_session.scalars(text("SELECT id FROM changes")).all() == [1]


def test_released_savepoint_waits_for_outer_commit(isolated_transaction_manager, committed_change_scopes):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        with database_write_transaction.database_write_session.begin_nested():
            database_write_transaction.database_write_session.execute(text("INSERT INTO changes VALUES (1)"))
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        assert committed_change_scopes == []
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]


@pytest.fixture
def configured_log_session(tmp_path):
    """Provide an isolated runtime logging session for post-commit diagnostics.

    Args:
        tmp_path: Temporary data home used by the log session.
    """
    application_runtime_settings = RuntimeAppSettings(library_root_path=tmp_path)
    with closing(configure_runtime_logging(application_runtime_settings, str(uuid4()))) as runtime_log_session:
        yield runtime_log_session


@pytest.mark.parametrize("is_logging_broken", [False, True])
def test_callback_failure_is_isolated_even_if_diagnostics_fail(
    application_database_endpoint,
    monkeypatch,
    is_logging_broken,
    capsys,
    configured_log_session,
):
    attempted_change_scopes = []

    def record_committed_notification(committed_change_scope):
        """Record one post-commit callback and reject the first delivery.

        Args:
            committed_change_scope: Scope delivered after transaction commit.
        """
        attempted_change_scopes.append(committed_change_scope)
        if len(attempted_change_scopes) == 1:
            raise AstroPhotoError(
                ApplicationErrorCode.DATABASE_BUSY,
                public_error_details={"path": "sensitive data"},
                failure_diagnostic_evidence=OperationFailureEvidence(
                    "read_database", "postgres_error", {"secret": "private value"}
                ),
            )

    def report_logging_failure(logging_event_name, **logging_event_fields):
        """Fail log emission to exercise the stderr fallback path."""
        raise OSError("logging failed")

    if is_logging_broken:
        monkeypatch.setattr(database_transaction_module._database_transaction_logger, "error", report_logging_failure)
    with DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_change_listener=record_committed_notification,
    ) as transaction_database_manager:
        with transaction_database_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.execute(text("INSERT INTO changes VALUES (1)"))
            database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
            database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
        with transaction_database_manager.open_read_session() as read_database_session:
            assert read_database_session.scalar(text("SELECT count(*) FROM changes")) == 1
        raw_log_record = read_session_snapshot(configured_log_session)[1]
    assert len(attempted_change_scopes) == 2
    assert set(attempted_change_scopes) == {DatabaseChangeScope.EQUIPMENT, DatabaseChangeScope.LIBRARY}
    if is_logging_broken:
        captured_stderr_output = capsys.readouterr().err
        assert (
            "publish_change" in captured_stderr_output
            and "sensitive data" not in captured_stderr_output
            and "private value" not in captured_stderr_output
        )
    else:
        parsed_diagnostic_event = json.loads(raw_log_record)
        assert parsed_diagnostic_event["event_name"] == "database.post_commit_failed"
        parsed_diagnostic_attributes = parsed_diagnostic_event["attributes"]
        assert parsed_diagnostic_attributes["phase"] == "publish_change"
        assert parsed_diagnostic_attributes["action"] == attempted_change_scopes[0]
        assert (
            parsed_diagnostic_attributes["stage"],
            parsed_diagnostic_attributes["reason_code"],
        ) == ("read_database", "postgres_error")
        assert parsed_diagnostic_attributes["error_code"] == "DATABASE_BUSY"
        assert b"sensitive data" not in raw_log_record and b"private value" not in raw_log_record


def test_cleanup_error_after_confirmed_commit_does_not_cancel_notification(
    isolated_transaction_manager,
    committed_change_scopes,
    monkeypatch,
    configured_log_session,
):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        session_close_method = database_write_transaction.database_write_session.close

        def close_failing_session():
            """Close the write session and then raise a cleanup failure."""
            session_close_method()
            raise OSError("cleanup failed")

        monkeypatch.setattr(database_write_transaction.database_write_session, "close", close_failing_session)
        database_write_transaction.database_write_session.execute(text("INSERT INTO changes VALUES (1)"))
        database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
    assert committed_change_scopes == [DatabaseChangeScope.LIBRARY]
    with isolated_transaction_manager.open_read_session() as read_database_session:
        assert read_database_session.scalar(text("SELECT count(*) FROM changes")) == 1
    raw_log_record = read_session_snapshot(configured_log_session)[1]
    parsed_diagnostic_event = json.loads(raw_log_record)
    assert parsed_diagnostic_event["event_name"] == "database.post_commit_failed"
    assert parsed_diagnostic_event["attributes"]["phase"] == "close_session"
    assert parsed_diagnostic_event["attributes"]["error_code"] == "INTERNAL_ERROR"
    assert b"cleanup failed" not in raw_log_record


def test_unbound_database_requires_no_host(application_database_endpoint):
    with DatabaseTransactionManager(application_database_endpoint, library_instance_id="first") as transaction_database_manager:
        with transaction_database_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.execute(text("INSERT INTO changes VALUES (1)"))
            database_write_transaction.register_change_scope(DatabaseChangeScope.EQUIPMENT)
        with transaction_database_manager.open_read_session() as read_database_session:
            assert read_database_session.scalar(text("SELECT count(*) FROM changes")) == 1


def test_sample_change_table_rejects_ungranted_updates(application_database_engine):
    with (
        pytest.raises(DBAPIError) as update_permission_failure,
        application_database_engine.connect() as application_role_connection,
    ):
        application_role_connection.exec_driver_sql("UPDATE changes SET id = 2")
    assert update_permission_failure.value.orig.sqlstate == "42501"
