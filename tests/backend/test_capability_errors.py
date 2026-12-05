from pathlib import Path
from types import SimpleNamespace

from astrophoto.core.errors import StorageError
from astrophoto.storage.lifecycle import StorageLifecycle
from astrophoto.system.status import status_payload


def test_status_distinguishes_database_health_errors_from_internal_defects(caplog, monkeypatch):
    monkeypatch.setattr("astrophoto.storage.notices.publish_notices", lambda _root: None)
    failure = None

    def health():
        if failure:
            raise failure

    storage = SimpleNamespace(db=SimpleNamespace(health=health), root=Path("data"),
                              workspaces=SimpleNamespace(instance_id="test-instance"))
    lifecycle = StorageLifecycle(Path("data"), lambda: storage)
    lifecycle.open()
    lifecycle.wait()
    runtime = SimpleNamespace(
        node_registered=lambda: True,
        routes_registered=True,
        trusted_local=True,
        processing_bundle=None,
        config=SimpleNamespace(extension_id="test", version="1", data_home=Path("data")),
        lifecycle=lifecycle,
    )
    assert status_payload(runtime)["capabilities"]["database"]["available"] is True
    failure = StorageError("DATABASE_INVALID")
    expected = status_payload(runtime)
    assert expected["status"] == "degraded"
    assert expected["capabilities"]["database"]["reason"] == "DATABASE_INVALID"
    failure = ValueError("private health failure")
    unexpected = status_payload(runtime)
    assert unexpected["status"] == "degraded"
    assert unexpected["capabilities"]["database"]["reason"] == "INTERNAL_STORAGE_ERROR"
    assert "private health failure" not in str(unexpected)
    assert "private health failure" in caplog.text



def test_status_reports_lifecycle_error_without_private_details(tmp_path):
    failure = StorageError("RECOVERY_REQUIRED", "private path", details={"path": "private"})
    lifecycle = StorageLifecycle(tmp_path / "data", lambda: (_ for _ in ()).throw(failure))
    runtime = SimpleNamespace(
        node_registered=lambda: True, routes_registered=True, trusted_local=True,
        processing_bundle=None, config=SimpleNamespace(extension_id="test", version="1"), lifecycle=lifecycle,
    )
    initial = status_payload(runtime)
    assert initial["storage"]["error"] is None
    assert initial["capabilities"]["database"]["reason"] == "STORAGE_NOT_OPEN"
    lifecycle.open()
    lifecycle.wait()
    result = status_payload(runtime)
    assert result["storage"]["error"] == {"code": "RECOVERY_REQUIRED", "message": "RECOVERY_REQUIRED"}
    assert result["capabilities"]["database"] == {"available": False, "reason": "RECOVERY_REQUIRED"}
    assert "private path" not in str(result)
    lifecycle.close()


def test_notice_read_failure_preserves_lifecycle_status_and_error(tmp_path, monkeypatch, caplog):
    from astrophoto.storage import notices

    def fail_notices(_root):
        raise StorageError("RECOVERY_REQUIRED", "private notice failure", details={"path": "private"})

    def fail_open():
        raise StorageError("DATABASE_INVALID")

    monkeypatch.setattr(notices, "list_notices", fail_notices)
    lifecycle = StorageLifecycle(tmp_path / "data", fail_open)
    initial = lifecycle.status()
    assert initial["status"] == "not_open"
    assert initial["error"] is None
    assert initial["notices"] == []
    assert initial["notice_error"]["code"] == "RECOVERY_REQUIRED"
    assert initial["notice_error"]["diagnostic_id"]
    lifecycle.open()
    failed = lifecycle.wait()
    assert failed["status"] == "waiting_user"
    assert failed["error"]["code"] == "DATABASE_INVALID"
    assert failed["notice_error"]["code"] == "RECOVERY_REQUIRED"
    runtime = SimpleNamespace(
        node_registered=lambda: True, routes_registered=True, trusted_local=True,
        processing_bundle=None, config=SimpleNamespace(extension_id="test", version="1"), lifecycle=lifecycle,
    )
    public = status_payload(runtime)
    assert public["storage"]["notice_error"] is None
    assert "private notice failure" not in str(public)
    assert "private notice failure" in caplog.text
    lifecycle.close()
