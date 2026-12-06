"""Persistent initialization notices and evidence-based settings recovery."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.storage.data_root import DataRoots
from astrophoto.storage.notices import acknowledge_notices, list_notices, publish_notices
from astrophoto.app import AstroPhotoRuntime


def open_root(root):
    storage = DataRoots(root).open(root, lambda path: AstroPhotoRuntime.initialize(path, {}))
    publish_notices(storage.root)
    return storage


def test_notices_persist_and_acknowledge_only_selected_ids(tmp_path):
    root = tmp_path / "data"
    open_root(root).close()
    created = list_notices(root)[0]
    assert created["type"] == "storage_created"
    (root / "config/settings.json").unlink()
    open_root(root).close()
    notices = list_notices(root)
    assert {n["type"] for n in notices} == {"storage_created", "settings_restored"}
    acknowledge_notices(root, [created["id"]])
    acknowledge_notices(root, [created["id"]])
    assert [n["type"] for n in list_notices(root)] == ["settings_restored"]
    open_root(root).close()
    assert len(list_notices(root)) == 1


def test_acknowledgement_ignores_unknown_and_unpublished_ids(tmp_path):
    from astrophoto.storage.initializer import acquire_bootstrap_lock
    from astrophoto.storage.notices import NOTICE_FILE, record_notice

    root = tmp_path / "data"
    open_root(root).close()
    created, = list_notices(root)
    with acquire_bootstrap_lock(root):
        record_notice(root, "settings_restored", {}, event_id="pending", pending=True)
    notice_path = root / NOTICE_FILE
    before = notice_path.read_bytes()
    unknown = [f"{index}-" + "x" * 1000 for index in range(65)]
    assert acknowledge_notices(root, [*unknown, "pending"]) == {"acknowledged": []}
    assert notice_path.read_bytes() == before
    assert acknowledge_notices(root, ["pending", created["id"]]) == {"acknowledged": [created["id"]]}
    after = notice_path.read_bytes()
    assert acknowledge_notices(root, [created["id"]]) == {"acknowledged": [created["id"]]}
    assert notice_path.read_bytes() == after
    publish_notices(root)
    assert [notice["id"] for notice in list_notices(root)] == ["pending"]


def test_acknowledged_settings_events_are_bounded_and_current_event_stays_acknowledged(tmp_path):
    from astrophoto.core.config import read_json
    from astrophoto.storage.notices import NOTICE_FILE

    root = tmp_path / "data"
    open_root(root).close()
    created, = list_notices(root)
    acknowledge_notices(root, [created["id"]])
    for _ in range(3):
        (root / "config/settings.json").unlink()
        open_root(root).close()
        restored, = list_notices(root)
        assert acknowledge_notices(root, [restored["id"]]) == {"acknowledged": [restored["id"]]}
        assert set(read_json(root / NOTICE_FILE)["acknowledged"]) == {created["id"], restored["id"]}
        open_root(root).close()
        assert list_notices(root) == []


def test_notices_size_limit_preserves_readable_file(tmp_path):
    from astrophoto.core.config import CONFIG_JSON_SIZE_LIMIT
    from astrophoto.storage.initializer import acquire_bootstrap_lock
    from astrophoto.storage.notices import NOTICE_FILE, record_notice

    root = tmp_path / "data"
    open_root(root).close()
    before = list_notices(root)
    notice_path = root / NOTICE_FILE
    content = notice_path.read_bytes()
    with acquire_bootstrap_lock(root), pytest.raises(StorageError, match="Storage notices exceed the size limit"):
        record_notice(root, "settings_restored", {"path": "例" * (CONFIG_JSON_SIZE_LIMIT // 3)}, event_id="large")
    assert notice_path.read_bytes() == content
    assert list_notices(root) == before


@pytest.mark.parametrize("backup_before_move", [True, False])
def test_moved_library_recovers_and_acknowledges_at_the_active_root(tmp_path, backup_before_move):
    from astrophoto.storage.lifecycle import StorageLifecycle, open_storage_resources

    old_root, new_root = tmp_path / "old", tmp_path / "new"
    backup = tmp_path / "backup.db"
    storage = open_root(old_root)
    try:
        workspace_id = storage.initial_workspace_id
        if backup_before_move:
            storage.db.backup(backup)
    finally:
        storage.close()
    DataRoots(old_root).move(old_root, new_root)
    if not backup_before_move:
        storage = open_root(old_root)
        try:
            storage.db.backup(backup)
        finally:
            storage.close()
    notice = list_notices(old_root)[0]
    old_database = old_root / "database/assets.db"
    old_contents = old_database.read_bytes()
    new_database = new_root / "database/assets.db"
    new_database.unlink()
    original_backup = backup.read_bytes()
    old_workspace = old_root / "storage/Local"

    lifecycle = StorageLifecycle(old_root, lambda: open_storage_resources(old_root, {}), coordinate=True)
    try:
        initial = lifecycle.status()
        assert initial["data_root"]["path"] == str(new_root)
        assert initial["notices"] == [notice]
        assert lifecycle.acknowledge_notices([notice["id"]]) == {"acknowledged": [notice["id"]]}
        assert list_notices(new_root) == []
        assert list_notices(old_root) == [notice]
        assert lifecycle.recover_database(str(backup))["status"] == "opening"
        result = lifecycle.wait()
        assert result["data_root"]["path"] == str(new_root)
        assert result["notices"] == []
        if backup_before_move:
            assert result["status"] == "waiting_user"
            assert result["error"]["code"] == "RECOVERY_REQUIRED"
            assert result["error"]["details"]["workspace_id"] == workspace_id
            assert result["error"]["details"]["path"] == str(old_workspace)
            assert lifecycle.storage is None
            assert not new_database.exists()
        else:
            assert result["status"] == "ready", result["error"]
            assert lifecycle.storage.workspaces.require(workspace_id) == new_root / "storage/Local"
            assert new_database.is_file()
        assert backup.read_bytes() == original_backup
        assert old_database.read_bytes() == old_contents
    finally:
        lifecycle.close()


def test_settings_recovery_reports_reset_quotas_and_workspace_order(tmp_path):
    root = tmp_path / "data"
    storage = open_root(root)
    try:
        initial = storage.initial_workspace_id
        secondary = storage.workspaces.register(str(tmp_path / "secondary"), "Secondary")["id"]
        revision = storage.snapshot("test")["settings_revision"]
        storage.capacity.configure(initial, 16_000, revision)
        storage.capacity.update_location_policy(order=[secondary, initial], quotas={initial: 8000},
                                                revision=revision + 1)
        configured = storage.snapshot("test")
        assert [row["id"] for row in configured["workspaces"]] == [secondary, initial]
        assert configured["workspaces"][1]["quota_bytes"] == 8000
        assert any(volume["quota_bytes"] == 16_000 for volume in configured["volumes"])
    finally:
        storage.close()

    (root / "config/settings.json").unlink()
    restored = open_root(root)
    try:
        snapshot = restored.snapshot("test")
        assert [row["id"] for row in snapshot["workspaces"]] == [initial, secondary]
        assert all(row["quota_bytes"] is None for row in snapshot["workspaces"])
        assert all(volume["quota_bytes"] is None for volume in snapshot["volumes"])
        notice = next(notice for notice in list_notices(root) if notice["type"] == "settings_restored")
        assert set(notice["details"]["defaults"]) == {
            "workspace", "cache", "preview", "volume_quotas", "location_quotas", "workspace_order",
        }
    finally:
        restored.close()


@pytest.mark.parametrize("commit_settings", [False, True])
def test_settings_restore_notice_requires_committed_settings(tmp_path, monkeypatch, commit_settings):
    from astrophoto.storage import runtime

    root = tmp_path / "data"
    storage = open_root(root)
    try:
        storage.update_settings(0, cache=31)
    finally:
        storage.close()
    settings = root / "config/settings.json"
    original_settings = settings.read_bytes()
    settings.unlink()
    before = list_notices(root)
    original_write = runtime.write_json_atomically

    def interrupt(path, data, **kwargs):
        if path == settings:
            if commit_settings:
                original_write(path, data, **kwargs)
            raise PermissionError("settings write interrupted")
        return original_write(path, data, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(runtime, "write_json_atomically", interrupt)
        with pytest.raises(PermissionError, match="settings write interrupted"):
            open_root(root)
    assert settings.exists() == commit_settings
    assert list_notices(root) == before
    if not commit_settings:
        settings.write_bytes(original_settings)

    open_root(root).close()
    restored = list_notices(root)
    assert [notice["type"] for notice in restored[len(before):]] == (
        ["settings_restored"] if commit_settings else []
    )
    open_root(root).close()
    assert list_notices(root) == restored


def test_acknowledging_old_settings_restore_during_new_restore_keeps_new_notice(tmp_path, monkeypatch):
    from astrophoto.storage import runtime

    root = tmp_path / "data"
    settings = root / "config/settings.json"
    open_root(root).close()
    settings.unlink()
    storage = open_root(root)
    try:
        updated = storage.update_settings(0, cache=31)
        assert "settings_restore_event_id" not in updated
    finally:
        storage.close()
    first = next(notice for notice in list_notices(root) if notice["type"] == "settings_restored")
    settings.unlink()

    recording, acknowledge_started, allow_recording = Event(), Event(), Event()
    original_record = runtime.record_notice

    def record(root, kind, details, **kwargs):
        if kind == "settings_restored":
            recording.set()
            assert allow_recording.wait(5)
        return original_record(root, kind, details, **kwargs)

    def acknowledge_first():
        acknowledge_started.set()
        return acknowledge_notices(root, [first["id"]])

    monkeypatch.setattr(runtime, "record_notice", record)
    with ThreadPoolExecutor(2) as pool:
        reopening = pool.submit(lambda: open_root(root).close())
        try:
            assert recording.wait(5)
            acknowledging = pool.submit(acknowledge_first)
            assert acknowledge_started.wait(5)
            assert not acknowledging.done()
        finally:
            allow_recording.set()
        assert acknowledging.result(timeout=5) == {"acknowledged": [first["id"]]}
        reopening.result(timeout=5)

    notices = [notice for notice in list_notices(root) if notice["type"] == "settings_restored"]
    assert len(notices) == 1
    assert notices[0]["id"] != first["id"]


def test_missing_settings_with_conflicting_workspace_is_not_recreated(tmp_path):
    root = tmp_path / "data"
    open_root(root).close()
    settings = root / "config/settings.json"
    settings.unlink()
    marker = root / "storage/Local/.astrophoto-workspace.json"
    marker.write_text("{}", encoding="utf-8")
    with pytest.raises(StorageError):
        open_root(root)
    assert not settings.exists()
    assert marker.read_text(encoding="utf-8") == "{}"


def test_interrupted_initialization_publishes_notice_only_after_retry(tmp_path, monkeypatch):
    from astrophoto.storage.operations import Operations

    root = tmp_path / "data"
    original = Operations.recover
    monkeypatch.setattr(Operations, "recover", lambda self: (_ for _ in ()).throw(RuntimeError("interrupted")))
    with pytest.raises(RuntimeError, match="interrupted"):
        open_root(root)
    assert list_notices(root) == []
    monkeypatch.setattr(Operations, "recover", original)
    open_root(root).close()
    assert [n["type"] for n in list_notices(root)] == ["storage_created"]


@pytest.mark.parametrize("unknown_content", [False, True])
def test_first_open_resumes_only_an_empty_unmarked_default_cache(tmp_path, monkeypatch, unknown_content):
    from astrophoto.storage import cache
    from astrophoto.storage.initializer import CACHE_MARKER, DEFAULT_CACHE, load_manifest

    root = tmp_path / "data"
    path = root / DEFAULT_CACHE

    def interrupt_before_marking(directory, _marker, _identity):
        directory.mkdir()
        raise OSError("interrupted after creating cache directory")

    with monkeypatch.context() as patch:
        patch.setattr(cache, "claim_directory", interrupt_before_marking)
        with pytest.raises(OSError, match="interrupted after creating cache directory"):
            open_root(root)
    assert not load_manifest(root)["initialized"]
    assert not list(path.iterdir())
    if unknown_content:
        foreign = path / "unknown"
        foreign.write_bytes(b"keep this file")
        with pytest.raises(StorageError) as blocked:
            open_root(root)
        assert blocked.value.code == "CACHE_IDENTITY_MISMATCH"
        assert foreign.read_bytes() == b"keep this file"
        assert not (path / CACHE_MARKER).exists()
    else:
        open_root(root).close()
        assert load_manifest(root)["initialized"]
        assert (path / CACHE_MARKER).is_file()


def test_reopening_existing_library_does_not_claim_empty_unmarked_cache(tmp_path):
    from astrophoto.storage.initializer import CACHE_MARKER, DEFAULT_CACHE

    root = tmp_path / "data"
    open_root(root).close()
    path = root / DEFAULT_CACHE
    (path / CACHE_MARKER).unlink()
    for child in path.iterdir():
        child.rmdir()
    with pytest.raises(StorageError) as blocked:
        open_root(root)
    assert blocked.value.code == "CACHE_IDENTITY_MISMATCH"
    assert not list(path.iterdir())


@pytest.mark.parametrize("contents", [
    "{bad json", '{"notices": [{}], "acknowledged": []}',
    '{"notices": [], "acknowledged": [1]}',
])
def test_corrupt_notices_are_reported_and_never_overwritten(tmp_path, contents):
    root = tmp_path / "data"
    (root / "config").mkdir(parents=True)
    notice_file = root / "config/notices.json"
    notice_file.write_text(contents, encoding="utf-8")
    with pytest.raises(StorageError, match="Invalid storage notices"):
        list_notices(root)
    with pytest.raises(StorageError, match="Invalid storage notices"):
        acknowledge_notices(root, ["any"])
    assert notice_file.read_text(encoding="utf-8") == contents


def test_lifecycle_reports_notice_corruption_without_masking_open_failure(tmp_path):
    from astrophoto.storage.lifecycle import StorageLifecycle

    root = tmp_path / "data"
    (root / "config").mkdir(parents=True)
    notice_file = root / "config/notices.json"
    notice_file.write_text("broken", encoding="utf-8")

    def fail_open():
        raise StorageError("DATABASE_INVALID")

    lifecycle = StorageLifecycle(root, fail_open)
    try:
        initial = lifecycle.status()
        assert initial["status"] == "not_open"
        assert initial["notices"] == []
        assert initial["notice_error"]["code"] == "RECOVERY_REQUIRED"
        lifecycle.open()
        failed = lifecycle.wait()
        assert failed["status"] == "waiting_user"
        assert failed["error"]["code"] == "DATABASE_INVALID"
        assert failed["notice_error"]["code"] == "RECOVERY_REQUIRED"
        assert notice_file.read_text(encoding="utf-8") == "broken"
    finally:
        lifecycle.close()


def test_lifecycle_reports_notice_permission_failure(tmp_path, monkeypatch):
    from astrophoto.storage import notices
    from astrophoto.storage.lifecycle import StorageLifecycle

    def inaccessible(_root):
        raise PermissionError("private path")

    monkeypatch.setattr(notices, "list_notices", inaccessible)
    lifecycle = StorageLifecycle(tmp_path / "data", lambda: None)
    try:
        status = lifecycle.status()
        assert status["status"] == "not_open"
        assert status["notices"] == []
        assert status["notice_error"] is not None
        assert "private path" not in status["notice_error"]["message"]
    finally:
        lifecycle.close()


@pytest.mark.parametrize("failure_point", ["root_registration", "on_ready"])
def test_success_notice_waits_for_complete_open_and_survives_retry(tmp_path, monkeypatch, failure_point):
    from astrophoto.storage import data_root
    from astrophoto.storage.lifecycle import StorageLifecycle

    root = tmp_path / "data"
    fail = [True]
    original_write = data_root.write_json_atomically

    def write_catalog(path, data, **kwargs):
        if (failure_point == "root_registration" and fail[0] and path.name == "roots.json"
                and any(isinstance(entry, dict) and entry.get("opened") for entry in data.values())):
            fail[0] = False
            raise OSError("registration failed")
        return original_write(path, data, **kwargs)

    monkeypatch.setattr(data_root, "write_json_atomically", write_catalog)

    def on_ready(_storage):
        assert list_notices(root) == []
        if failure_point == "on_ready" and fail[0]:
            fail[0] = False
            raise RuntimeError("callback failed")

    lifecycle = StorageLifecycle(root, lambda: DataRoots(root).open(
        root, lambda path: AstroPhotoRuntime.initialize(path, {})), on_ready=on_ready)
    try:
        lifecycle.open()
        failed = lifecycle.wait()
        assert failed["status"] in {"waiting_retry", "waiting_user"}
        assert list_notices(root) == []
        lifecycle.open()
        ready = lifecycle.wait()
        assert ready["status"] == "ready"
        assert [notice["type"] for notice in ready["notices"]] == ["storage_created"]
    finally:
        lifecycle.close()

