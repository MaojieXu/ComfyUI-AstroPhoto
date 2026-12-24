import json
from contextlib import closing
from uuid import uuid4

import pytest
from sqlalchemy import text
from tests.support.logging import read_session_snapshot

from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.database import ChangeScope, Database
from astrophoto.database import session as session_module


@pytest.fixture(autouse=True)
def change_table(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE changes (id INTEGER PRIMARY KEY)")


def test_callback_reads_committed_rows_after_session_close(database_path, monkeypatch):
    observed = []
    closed = False

    def notify(scope):
        with db.read() as reader:
            observed.append((scope, closed, reader.scalar(text("SELECT count(*) FROM changes"))))

    with closing(Database(database_path, instance_id="first", on_change=notify)) as db, db.write() as tx:
        close = tx.session.close

        def track_close():
            nonlocal closed
            close()
            closed = True

        monkeypatch.setattr(tx.session, "close", track_close)
        tx.session.execute(text("INSERT INTO changes VALUES (1)"))
        tx.changed(ChangeScope.LIBRARY)
        assert observed == []
    assert observed == [(ChangeScope.LIBRARY, True, 1)]


def test_changes_are_explicit_and_coalesced_per_scope_per_transaction(database, notifications):
    with database.write() as tx:
        tx.session.execute(text("INSERT INTO changes VALUES (1), (2)"))
        tx.changed(ChangeScope.LIBRARY)
        tx.changed(ChangeScope.EQUIPMENT)
        tx.changed(ChangeScope.LIBRARY)
    assert len(notifications) == 2
    assert set(notifications) == {ChangeScope.EQUIPMENT, ChangeScope.LIBRARY}
    notifications.clear()
    with database.write() as tx:
        tx.session.execute(text("DELETE FROM changes WHERE id=99"))
    assert notifications == []
    with database.write() as tx:
        tx.session.execute(text("DELETE FROM changes"))
        tx.changed(ChangeScope.LIBRARY)
    assert notifications == [ChangeScope.LIBRARY]


def test_savepoint_cannot_leak_changes_into_outer_commit(database, notifications):
    with database.write() as tx:
        tx.session.execute(text("INSERT INTO changes VALUES (1)"))
        tx.changed(ChangeScope.EQUIPMENT)
        with pytest.raises(RuntimeError, match="savepoint"), tx.session.begin_nested():
            tx.session.execute(text("INSERT INTO changes VALUES (2)"))
            tx.changed(ChangeScope.LIBRARY)
        assert notifications == []
    assert notifications == [ChangeScope.EQUIPMENT]
    with database.read() as reader:
        assert reader.scalars(text("SELECT id FROM changes")).all() == [1]


def test_released_savepoint_waits_for_outer_commit(database, notifications):
    with database.write() as tx:
        with tx.session.begin_nested():
            tx.session.execute(text("INSERT INTO changes VALUES (1)"))
        tx.changed(ChangeScope.LIBRARY)
        assert notifications == []
    assert notifications == [ChangeScope.LIBRARY]


@pytest.fixture
def log(tmp_path):
    settings = RuntimeAppSettings(data_home=tmp_path)
    with closing(configure_runtime_logging(settings, str(uuid4()))) as session:
        yield session


@pytest.mark.parametrize("broken_log", [False, True])
def test_callback_failure_is_isolated_even_if_diagnostics_fail(database_path, monkeypatch, broken_log, capsys, log):
    attempted = []

    def notify(scope):
        """Simulate failure of a post-commit subscriber."""
        attempted.append(scope)
        if len(attempted) == 1:
            raise AstroPhotoError(
                ApplicationErrorCode.DATABASE_BUSY,
                details={"path": "sensitive data"},
                diagnostic=OperationFailureEvidence("read_database", "postgres_error", {"secret": "private value"}),
            )

    def fail_log(event, **fields):
        raise OSError("logging failed")

    if broken_log:
        monkeypatch.setattr(session_module._logger, "error", fail_log)
    with closing(Database(database_path, instance_id="first", on_change=notify)) as db:
        with db.write() as tx:
            tx.session.execute(text("INSERT INTO changes VALUES (1)"))
            tx.changed(ChangeScope.EQUIPMENT)
            tx.changed(ChangeScope.LIBRARY)
        with db.read() as reader:
            assert reader.scalar(text("SELECT count(*) FROM changes")) == 1
        raw = read_session_snapshot(log)[1]
    assert len(attempted) == 2
    assert set(attempted) == {ChangeScope.EQUIPMENT, ChangeScope.LIBRARY}
    if broken_log:
        stderr = capsys.readouterr().err
        assert "publish_change" in stderr and "sensitive data" not in stderr and "private value" not in stderr
    else:
        event = json.loads(raw)
        assert event["event_name"] == "database.post_commit_failed"
        attrs = event["attributes"]
        assert attrs["phase"] == "publish_change"
        assert attrs["action"] == attempted[0]
        assert (attrs["stage"], attrs["reason_code"]) == ("read_database", "postgres_error")
        assert attrs["error_code"] == "DATABASE_BUSY"
        assert b"sensitive data" not in raw and b"private value" not in raw


def test_cleanup_error_after_confirmed_commit_does_not_cancel_notification(database, notifications, monkeypatch, log):
    with database.write() as tx:
        close = tx.session.close

        def failing_close():
            close()
            raise OSError("cleanup failed")

        monkeypatch.setattr(tx.session, "close", failing_close)
        tx.session.execute(text("INSERT INTO changes VALUES (1)"))
        tx.changed(ChangeScope.LIBRARY)
    assert notifications == [ChangeScope.LIBRARY]
    with database.read() as reader:
        assert reader.scalar(text("SELECT count(*) FROM changes")) == 1
    raw = read_session_snapshot(log)[1]
    event = json.loads(raw)
    assert event["event_name"] == "database.post_commit_failed"
    assert event["attributes"]["phase"] == "close_session"
    assert event["attributes"]["error_code"] == "INTERNAL_ERROR"
    assert b"cleanup failed" not in raw


def test_unbound_database_does_not_require_a_host(database_path):
    with closing(Database(database_path, instance_id="first")) as db:
        with db.write() as tx:
            tx.session.execute(text("INSERT INTO changes VALUES (1)"))
            tx.changed(ChangeScope.EQUIPMENT)
        with db.read() as reader:
            assert reader.scalar(text("SELECT count(*) FROM changes")) == 1
