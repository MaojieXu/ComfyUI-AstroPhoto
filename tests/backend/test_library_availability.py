from types import SimpleNamespace
from uuid import uuid4

import pytest

from astrophoto.assets.library.service import PhotographyLibrary
from astrophoto.app import AstroPhotoRuntime
from astrophoto.core.errors import StorageError
from astrophoto.database.models import Asset


def test_workspace_unavailability_is_cached_but_internal_errors_propagate(tmp_path):
    calls = []
    failure = StorageError("WORKSPACE_OFFLINE")

    def require(workspace, *, write):
        calls.append(workspace)
        raise failure

    runtime = SimpleNamespace(db=None, workspaces=SimpleNamespace(require=require))
    library = PhotographyLibrary(runtime)
    location = SimpleNamespace(workspace_id="workspace", relative_key="image.fit")
    roots = {}
    assert library._check_availability(None, {}, location, roots) == {"available": False, "reason": "WORKSPACE_OFFLINE"}
    assert library._check_availability(None, {}, location, roots) == {"available": False, "reason": "WORKSPACE_OFFLINE"}
    assert calls == ["workspace"]

    failure = StorageError("INTERNAL_STORAGE_ERROR")
    with pytest.raises(StorageError) as caught:
        library._check_availability(None, {}, location, {})
    assert caught.value is failure


def test_missing_file_is_unavailable_but_unexpected_storage_failure_propagates(tmp_path, monkeypatch):
    runtime = SimpleNamespace(db=None, workspaces=SimpleNamespace(require=lambda _workspace, **_kwargs: tmp_path))
    library = PhotographyLibrary(runtime)
    location = SimpleNamespace(workspace_id="workspace", relative_key="missing.fit")
    assert library._check_availability(None, {}, location, {}) == {"available": False, "reason": "SOURCE_NOT_FOUND"}

    def fail(_path):
        raise StorageError("RECOVERY_REQUIRED")

    monkeypatch.setattr("astrophoto.assets.library.service.source_stat", fail)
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
    location = SimpleNamespace(workspace_id="workspace", relative_key="image.fit")
    roots = {}
    for _ in range(2):
        assert library._check_availability(None, {}, location, roots) == {"available": False, "reason": "SOURCE_UNREADABLE"}
    assert calls == ["workspace"]


def test_registered_group_asset_without_storage_location_names_missing_record(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    ident = str(uuid4())
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(Asset(id=ident, name="missing.fit", size_bytes=1, mtime_ns=1))
        with runtime.db.session(transaction="read") as session, pytest.raises(StorageError) as caught:
            runtime.library.assets_by_ids(session, [ident])
        assert caught.value.code == "RECOVERY_REQUIRED"
        assert caught.value.details == {"asset_id": ident}
        assert caught.value.diagnostic.reason_code == "asset_location_missing"
    finally:
        runtime.close()
