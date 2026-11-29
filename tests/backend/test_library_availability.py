from types import SimpleNamespace

import pytest

from astrophoto.assets.library import PhotographyLibrary
from astrophoto.core.errors import StorageError


def test_workspace_unavailability_is_cached_but_internal_errors_propagate(tmp_path):
    calls = []
    failure = StorageError("WORKSPACE_OFFLINE")

    def require(workspace, *, write):
        calls.append(workspace)
        raise failure

    runtime = SimpleNamespace(db=None, workspaces=SimpleNamespace(require=require))
    library = PhotographyLibrary(runtime)
    location = SimpleNamespace(workspace_id="workspace", storage_mode="managed", relative_key="image.fit")
    roots = {}
    assert library._check_availability(None, {}, location, roots) == {"available": False, "reason": "WORKSPACE_OFFLINE"}
    assert library._check_availability(None, {}, location, roots) == {"available": False, "reason": "WORKSPACE_OFFLINE"}
    assert calls == ["workspace"]

    failure = StorageError("INTERNAL_STORAGE_ERROR")
    with pytest.raises(StorageError) as caught:
        library._check_availability(None, {}, location, {})
    assert caught.value is failure


def test_missing_file_is_unavailable_but_unexpected_storage_failure_propagates(tmp_path, monkeypatch):
    runtime = SimpleNamespace(db=None)
    library = PhotographyLibrary(runtime)
    location = SimpleNamespace(workspace_id=None, storage_mode="external_reference", external_collection_id=None, external_path=str(tmp_path / "missing.fit"))
    assert library._check_availability(None, {}, location, {}) == {"available": False, "reason": "SOURCE_NOT_FOUND"}

    def fail(_path):
        raise StorageError("RECOVERY_REQUIRED")

    monkeypatch.setattr("astrophoto.assets.library.source_stat", fail)
    with pytest.raises(StorageError) as caught:
        library._check_availability(None, {}, location, {})
    assert caught.value.code == "RECOVERY_REQUIRED"


def test_workspace_os_error_is_cached_as_unreadable():
    calls = []

    def require(workspace, *, write):
        calls.append(workspace)
        raise OSError("workspace unavailable")

    runtime = SimpleNamespace(db=None, workspaces=SimpleNamespace(require=require))
    library = PhotographyLibrary(runtime)
    location = SimpleNamespace(workspace_id="workspace", storage_mode="managed", relative_key="image.fit")
    roots = {}
    for _ in range(2):
        assert library._check_availability(None, {}, location, roots) == {"available": False, "reason": "SOURCE_UNREADABLE"}
    assert calls == ["workspace"]
