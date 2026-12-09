"""Database and storage refusals carry the stage and reason their owner observed."""

import sqlite3
from types import SimpleNamespace

import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.core.errors import StorageError
from astrophoto.database.manager import DatabaseManager
from astrophoto.storage.config import load_storage_settings
from astrophoto.storage.lifecycle import StorageLifecycle


@pytest.fixture
def service(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    yield storage
    storage.operations.pool.shutdown(wait=True)


def observed(error):
    evidence = error.value.diagnostic
    assert evidence is not None and evidence.observed == {}
    return evidence.stage, evidence.reason_code


def test_asset_database_open_reports_the_rejected_state(tmp_path):
    with pytest.raises(StorageError) as missing:
        DatabaseManager(tmp_path / "missing.db").initialize("instance", creating=False)
    assert (missing.value.code, observed(missing)) == ("RECOVERY_REQUIRED", ("open_asset_database", "read_failed"))

    unsupported = tmp_path / "unsupported.db"
    with sqlite3.connect(unsupported) as connection:
        connection.execute("PRAGMA user_version=2")
    with pytest.raises(StorageError) as schema:
        DatabaseManager(unsupported).initialize("instance", creating=False)
    assert (schema.value.code, observed(schema)) == ("DEV_SCHEMA_RESET_REQUIRED",
                                                     ("open_asset_database", "store_schema_invalid"))


def test_asset_database_health_reports_the_check_stage(tmp_path):
    with pytest.raises(StorageError) as missing:
        DatabaseManager(tmp_path / "missing.db").health()
    assert (missing.value.code, observed(missing)) == ("DATABASE_INVALID", ("check_asset_database", "read_failed"))


def test_lifecycle_refusals_name_the_request_stage(tmp_path):
    storage = SimpleNamespace(root=tmp_path, workspaces=SimpleNamespace(instance_id="instance"), close=lambda: None)
    lifecycle = StorageLifecycle(tmp_path, lambda: storage)
    lifecycle.open()
    assert lifecycle.wait()["status"] == "ready"
    with pytest.raises(StorageError) as taken:
        lifecycle.recover_database(str(tmp_path / "source.db"))
    assert (taken.value.code, observed(taken)) == ("TARGET_NOT_EMPTY", ("recover_asset_database", "state_conflict"))

    lifecycle.close()
    with pytest.raises(StorageError) as closed:
        lifecycle.open()
    assert (closed.value.code, observed(closed)) == ("STORAGE_UNAVAILABLE", ("open_storage", "storage_closing"))
    with pytest.raises(StorageError) as acknowledged:
        lifecycle.acknowledge_notices(["notice"])
    assert (acknowledged.value.code, observed(acknowledged)) == ("STORAGE_UNAVAILABLE",
                                                                ("acknowledge_notices", "storage_closing"))


def test_workspace_and_receipt_lookups_name_their_stage(service):
    with pytest.raises(StorageError) as workspace:
        service.workspaces.get("00000000-0000-0000-0000-000000000000")
    assert (workspace.value.code, observed(workspace)) == ("WORKSPACE_NOT_FOUND", ("read_workspace", "lookup_missing"))

    with pytest.raises(StorageError) as receipt:
        service.operations.get("00000000-0000-0000-0000-000000000000")
    assert (receipt.value.code, observed(receipt)) == ("OPERATION_NOT_FOUND", ("read_task_receipt", "lookup_missing"))

    with pytest.raises(StorageError) as revision:
        service.update_settings(99, cache=10)
    assert (revision.value.code, observed(revision)) == ("REVISION_CONFLICT",
                                                        ("apply_storage_settings", "revision_mismatch"))


def test_workspace_changes_name_their_stage(service, tmp_path):
    default_id = load_storage_settings(service.root)["workspace"]["default_workspace_id"]
    with pytest.raises(StorageError) as default:
        service.workspaces.update(default_id, 0, enabled=False)
    assert (default.value.code, observed(default)) == ("DEFAULT_WORKSPACE_REQUIRED",
                                                      ("update_workspace", "state_conflict"))

    archive = service.workspaces.register(str(tmp_path / "archive"), "Archive")
    with pytest.raises(StorageError) as stale:
        service.workspaces.update(archive["id"], 99, name="Renamed")
    assert (stale.value.code, observed(stale)) == ("REVISION_CONFLICT", ("update_workspace", "revision_mismatch"))


def test_capacity_and_cache_rejections_name_their_stage(service):
    with pytest.raises(StorageError) as disk:
        service.capacity.check(service.root, 2**62)
    assert (disk.value.code, observed(disk)) == ("INSUFFICIENT_DISK_SPACE",
                                                 ("check_storage_capacity", "insufficient_disk_space"))

    with pytest.raises(StorageError) as scope:
        service.cache.clear_owned_cache("bogus")
    assert (scope.value.code, observed(scope)) == ("INVALID_CACHE_SCOPE", ("clear_cache", "validate_input"))

    with pytest.raises(StorageError) as revision:
        service.cache.configure(str(service.root), 10, 99)
    assert (revision.value.code, observed(revision)) == ("REVISION_CONFLICT",
                                                        ("configure_cache", "revision_mismatch"))


def test_task_transition_uses_the_worker_evidence_as_the_primary_event(monkeypatch):
    from contextlib import nullcontext
    from astrophoto.core.errors import FailureEvidence
    from astrophoto.storage import operations as module

    events = []

    def record(name, phase, **fields):
        event_id = f"00000000-0000-0000-0000-{len(events):012d}"
        events.append((name, {"phase": phase, **fields}, event_id))
        return event_id

    monkeypatch.setattr(module.runlog, "record", record)
    monkeypatch.setattr(module, "write_operation", lambda *_args, **_kwargs: None)
    ops = module.Operations.__new__(module.Operations)
    ops.db = SimpleNamespace(session=lambda **_kwargs: nullcontext(None))

    evidence = FailureEvidence("stage_import_copy", "file_copy_failed")
    event_id = ops.advance("operation", phase="failed", error="FILE_COPY_FAILED", evidence=evidence)
    assert event_id == "00000000-0000-0000-0000-000000000000"
    assert (events[0][0], events[0][1]["phase"]) == ("operation.transition", "finished")
    assert events[0][1]["stage"] == "stage_import_copy"
    assert events[0][1]["reason_code"] == "file_copy_failed"
    assert events[0][1]["error_code"] == "FILE_COPY_FAILED"
    assert events[0][1]["failure_role"] == "primary"


def test_worker_failure_relays_the_terminal_event_instead_of_a_second_primary(monkeypatch):
    from contextlib import nullcontext
    from astrophoto.core.errors import FailureEvidence, StorageError
    from astrophoto.storage import operations as module

    events = []

    def record(name, phase, **fields):
        event_id = f"00000000-0000-0000-0000-{len(events):012d}"
        events.append((name, {"phase": phase, **fields}, event_id))
        return event_id

    monkeypatch.setattr(module.runlog, "record", record)
    monkeypatch.setattr(module, "write_operation", lambda *_args, **_kwargs: None)
    ops = module.Operations.__new__(module.Operations)
    ops.db = SimpleNamespace(session=lambda **_kwargs: nullcontext(None))
    row = SimpleNamespace(id="operation", kind="import", phase="importing", plan={}, receipt={})
    ops.get = lambda _id: SimpleNamespace(kind="import", phase="failed", error="FILE_COPY_FAILED", receipt={})

    def fail(_row):
        raise StorageError("FILE_COPY_FAILED", diagnostic=FailureEvidence("stage_import_copy", "file_copy_failed"))

    ops.runtime = SimpleNamespace(imports=SimpleNamespace(run=fail))
    ops._run_worker(row)

    kinds = [(name, fields.get("failure_role")) for name, fields, _ in events]
    assert kinds == [("operation.attempt", None), ("operation.transition", "primary"),
                     ("operation.attempt", "propagated")]
    transition_id = events[1][2]
    assert events[2][1]["cause_event_id"] == transition_id
    assert events[2][1]["stage"] == "stage_import_copy"
    assert events[2][1]["reason_code"] == "file_copy_failed"
    assert events[2][1]["error_code"] == "FILE_COPY_FAILED"
