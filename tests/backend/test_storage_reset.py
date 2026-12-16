"""Recovery prerequisites and live work guards for whole-root rebuilds."""

from pathlib import Path

import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.core.errors import StorageError
from astrophoto.storage.initializer import DATABASE_FILE
from astrophoto.storage.reset import recovery_hints, require_idle
from astrophoto.storage.root_rebuild import rebuild_record_path


@pytest.fixture
def storage(tmp_path):
    service = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    yield service
    service.close()


def corrupt_settings(root: Path) -> None:
    (root / "config/settings.json").write_text("{\"revision\": 1, \"unknown\": true}", encoding="utf-8")


def test_recovery_hints_follow_the_actual_cause(storage):
    root = storage.root
    storage.close()
    assert recovery_hints(root) == {"config_invalid": False, "database_recovery_available": False}

    original = (root / DATABASE_FILE).read_bytes()
    (root / DATABASE_FILE).unlink()
    assert recovery_hints(root) == {"config_invalid": False, "database_recovery_available": True}
    Path(str(root / DATABASE_FILE) + "-wal").write_bytes(b"sidecar")
    assert recovery_hints(root)["database_recovery_available"] is False
    Path(str(root / DATABASE_FILE) + "-wal").unlink()
    (root / DATABASE_FILE).write_bytes(original)

    corrupt_settings(root)
    assert recovery_hints(root) == {"config_invalid": True, "database_recovery_available": False}
    (root / "config/settings.json").unlink()
    assert recovery_hints(root) == {"config_invalid": False, "database_recovery_available": False}
    (root / DATABASE_FILE).unlink()
    assert recovery_hints(root)["database_recovery_available"] is True

    rebuild_record_path(root).touch()
    assert recovery_hints(root)["database_recovery_available"] is False


def test_reset_refuses_active_storage_work(storage):
    operation = storage.operations.create("import", "blocking", {}, {"workspace_id": storage.initial_workspace_id})
    try:
        with pytest.raises(StorageError) as rejected:
            require_idle(storage)
        assert rejected.value.code == "STORAGE_BUSY"
        assert rejected.value.details["active_operations"] == [
            {"id": operation.id, "kind": "import", "phase": "queued"}]
    finally:
        storage.operations.advance(operation.id, phase="cancelled")
