from pathlib import Path
from types import SimpleNamespace

from astrophoto.core.errors import StorageError
from astrophoto.storage.lifecycle import StorageLifecycle
from astrophoto.system.status import status_payload


def test_status_distinguishes_database_health_errors_from_internal_defects(caplog):
    failure = None

    def health():
        if failure:
            raise failure

    storage = SimpleNamespace(db=SimpleNamespace(health=health), root=Path("data"),
                              workspaces=SimpleNamespace(instance_id="test-instance"))
    lifecycle = StorageLifecycle(Path("data"), lambda: storage)
    lifecycle.open()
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
