"""Lifecycle requests share one asynchronous operation and stop cleanly."""

import errno
from threading import Event, Thread
from time import monotonic
from types import SimpleNamespace

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.storage.lifecycle import StorageLifecycle


def test_concurrent_open_requests_reuse_one_background_attempt(tmp_path):
    started, release = Event(), Event()
    calls = []
    storage = SimpleNamespace(root=tmp_path, workspaces=SimpleNamespace(instance_id="instance"), close=lambda: None)

    def open_resources():
        calls.append(1)
        started.set()
        assert release.wait(5)
        return storage

    lifecycle = StorageLifecycle(tmp_path, open_resources)
    try:
        assert lifecycle.open()["status"] == "opening"
        assert started.wait(5)
        assert lifecycle.open()["status"] == "opening"
        assert len(calls) == 1
        release.set()
        lifecycle.wait()
        assert lifecycle.status()["status"] == "ready"
        assert lifecycle.open()["status"] == "ready"
        assert len(calls) == 1
    finally:
        release.set()
        lifecycle.close()


def test_close_waits_for_inflight_open_and_closes_result(tmp_path):
    started, release, closed = Event(), Event(), Event()
    storage = SimpleNamespace(root=tmp_path, workspaces=SimpleNamespace(instance_id="instance"), close=closed.set)

    def open_resources():
        started.set()
        assert release.wait(5)
        return storage

    lifecycle = StorageLifecycle(tmp_path, open_resources)
    lifecycle.open()
    assert started.wait(5)
    thread = Thread(target=lifecycle.close)
    thread.start()
    try:
        assert not closed.wait(0.1)
        release.set()
        thread.join(5)
        assert not thread.is_alive()
        assert closed.is_set()
        assert lifecycle.status()["status"] == "closed"
        with pytest.raises(StorageError) as exc:
            lifecycle.open()
        assert exc.value.code == "STORAGE_UNAVAILABLE"
    finally:
        release.set()
        thread.join(5)


def test_close_drains_accepted_notice_write_and_rejects_new_writes(tmp_path, monkeypatch):
    from astrophoto.storage import notices

    started, release, closed = Event(), Event(), Event()
    writes, receipts = [], []
    storage = SimpleNamespace(root=tmp_path, workspaces=SimpleNamespace(instance_id="instance"), close=closed.set)
    lifecycle = StorageLifecycle(tmp_path, lambda: storage)

    def acknowledge(root, ids):
        writes.append((root, ids))
        started.set()
        assert release.wait(5)
        return {"acknowledged": ids}

    monkeypatch.setattr(notices, "acknowledge_notices", acknowledge)
    lifecycle.open()
    assert lifecycle.wait()["status"] == "ready"
    writer = Thread(target=lambda: receipts.append(lifecycle.acknowledge_notices(["accepted"])))
    closer = Thread(target=lifecycle.close)
    writer.start()
    try:
        assert started.wait(5)
        closer.start()
        deadline = monotonic() + 5
        while lifecycle.phase != "closing" and monotonic() < deadline:
            assert not closed.wait(0.01)
        assert lifecycle.phase == "closing"
        with pytest.raises(StorageError) as closing:
            lifecycle.acknowledge_notices(["while-closing"])
        assert closing.value.code == "STORAGE_UNAVAILABLE"
    finally:
        release.set()
        writer.join(5)
        if closer.ident is not None:
            closer.join(5)
        else:
            lifecycle.close()
    assert closed.is_set()
    assert lifecycle.phase == "closed"
    with pytest.raises(StorageError) as after_close:
        lifecycle.acknowledge_notices(["after-close"])
    assert after_close.value.code == "STORAGE_UNAVAILABLE"
    assert writes == [(tmp_path, ["accepted"])]
    assert receipts == [{"acknowledged": ["accepted"]}]


def test_retry_keeps_error_during_attempt_and_recovers_without_another_request(tmp_path):
    retry_started, release = Event(), Event()
    calls = []
    storage = SimpleNamespace(root=tmp_path, workspaces=SimpleNamespace(instance_id="instance"), close=lambda: None)

    def open_resources():
        calls.append(1)
        if len(calls) == 1:
            raise PermissionError(errno.EACCES, "private detail")
        retry_started.set()
        assert release.wait(5)
        return storage

    lifecycle = StorageLifecycle(tmp_path, open_resources)
    lifecycle.RETRY_SECONDS = 0.1
    try:
        lifecycle.open()
        failed = lifecycle.wait()
        assert failed["status"] == "waiting_retry"
        assert failed["error"]["code"] == "STORAGE_PATH_UNWRITABLE"
        assert failed["next_retry_at"] is not None
        assert retry_started.wait(5)
        retrying = lifecycle.status()
        assert retrying["status"] == "opening"
        assert retrying["error"] == failed["error"]
        release.set()
        ready = lifecycle.wait()
        assert ready["status"] == "ready"
        assert ready["error"] is None
        assert ready["next_retry_at"] is None
        assert len(calls) == 2
    finally:
        release.set()
        lifecycle.close()



@pytest.mark.parametrize("mode", ["temporary_source", "invalid_source", "open_after_copy"])
def test_recovery_retries_the_right_stage(tmp_path, monkeypatch, mode):
    from astrophoto.storage import recovery

    retry_started, release = Event(), Event()
    copies, opens = [], []
    storage = SimpleNamespace(root=tmp_path, workspaces=SimpleNamespace(instance_id="instance"), close=lambda: None)

    def recover(_root, source):
        copies.append(source)
        if len(copies) == 1 and mode == "temporary_source":
            raise PermissionError(errno.EACCES, "temporarily inaccessible")
        if mode == "invalid_source":
            raise StorageError("DATABASE_INVALID")

    def open_resources():
        opens.append(1)
        if len(opens) == 1 and mode == "open_after_copy":
            raise PermissionError(errno.EACCES, "temporarily inaccessible")
        retry_started.set()
        assert release.wait(5)
        return storage

    monkeypatch.setattr(recovery, "recover_database", recover)
    lifecycle = StorageLifecycle(tmp_path, open_resources)
    lifecycle.RETRY_SECONDS = 0.1
    try:
        lifecycle.recover_database(str(tmp_path / "source.db"))
        failed = lifecycle.wait()
        assert failed["status"] == ("waiting_user" if mode == "invalid_source" else "waiting_retry")
        assert retry_started.wait(5)
        release.set()
        assert lifecycle.wait()["status"] == "ready"
        assert copies == ([str(tmp_path / "source.db")] * (2 if mode == "temporary_source" else 1))
    finally:
        release.set()
        lifecycle.close()



def test_relocation_drains_inflight_requests_before_the_snapshot(tmp_path, monkeypatch):
    from astrophoto.storage import data_root

    storage = SimpleNamespace(root=tmp_path, workspaces=SimpleNamespace(instance_id="instance"),
                              close=lambda: None)
    moved, closed_before_move = Event(), []
    replacement = SimpleNamespace(root=tmp_path / "moved", workspaces=SimpleNamespace(instance_id="instance"),
                                  close=lambda: None)

    class Roots:
        def __init__(self, path):
            self.path = tmp_path / "moved" if "moved" in str(path) else tmp_path

        def plan(self, _source, _target):
            return {"files": 1, "copy_bytes": 1, "free_bytes": 1, "external_workspaces": []}

        def move(self, _source, _target, progress=None):
            closed_before_move.append(len(closures))
            if progress is not None:
                progress(1, None)
            moved.set()

    closures = []
    storage.close = lambda: closures.append(1)
    monkeypatch.setattr(data_root, "DataRoots", Roots)
    resources = iter([storage, replacement])
    lifecycle = StorageLifecycle(tmp_path, lambda: next(resources))
    try:
        lifecycle.open()
        lifecycle.wait()
        with lifecycle.storage_request() as leased:
            assert leased is storage
            lifecycle.relocate(str(tmp_path / "moved"))
            assert lifecycle.status()["status"] == "relocating"
            assert not moved.wait(0.5)
        assert moved.wait(5)
        assert lifecycle.wait()["status"] == "ready"
        assert closed_before_move == [1]
        assert lifecycle.status()["data_root"]["path"] == str(tmp_path / "moved")
    finally:
        lifecycle.close()


def test_relocation_publishes_the_reopened_runtime_to_ready_callbacks(tmp_path, monkeypatch):
    from astrophoto.storage import data_root

    storage = SimpleNamespace(root=tmp_path, workspaces=SimpleNamespace(instance_id="instance"),
                              close=lambda: None)
    replacement = SimpleNamespace(root=tmp_path / "moved", workspaces=SimpleNamespace(instance_id="instance"),
                                  close=lambda: None)
    published = []
    resources = iter([storage, replacement])
    lifecycle = StorageLifecycle(tmp_path, lambda: next(resources), on_ready=published.append)

    class Roots:
        def __init__(self, _path):
            pass

        def plan(self, _source, _target):
            return {"files": 1, "copy_bytes": 1, "free_bytes": 1, "external_workspaces": []}

        def move(self, _source, _target, progress=None):
            if progress is not None:
                progress(1, None)

    monkeypatch.setattr(data_root, "DataRoots", Roots)
    try:
        lifecycle.open()
        lifecycle.wait()
        assert published == [storage]
        lifecycle.relocate(str(tmp_path / "moved"))
        assert lifecycle.wait()["status"] == "ready"
        assert published == [storage, replacement]
    finally:
        lifecycle.close()
