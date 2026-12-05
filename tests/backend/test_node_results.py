from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from astrophoto.storage.node_results import NodeResultStore
from astrophoto.storage.manager import fingerprint
from astrophoto.core.errors import StorageError


def test_failed_preview_publish_preserves_previous_output_set(tmp_path, monkeypatch):
    scope = NodeResultStore(tmp_path).for_scope(str(uuid4()))

    def prepare(work, contents):
        image = scope.output(work, "image", "result.fit")
        report = scope.output(work, "report", "report.csv")
        preview = scope.preview(work, "image.png")
        for path in (image, report, preview):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)
        return image, report, preview

    with scope.prepare() as temporary:
        work = Path(temporary)
        scope.publish(work, files=prepare(work, b"old"))

    rename = Path.rename
    with scope.prepare() as temporary:
        work = Path(temporary)
        staged = prepare(work, b"new")

        def fail_preview(source, target):
            if source == work / "previews":
                raise OSError("preview publish failed")
            return rename(source, target)

        monkeypatch.setattr(Path, "rename", fail_preview)
        with pytest.raises(OSError, match="preview publish failed"):
            scope.publish(work, files=staged)

    assert scope.output(scope.root, "image", "result.fit").read_bytes() == b"old"
    assert scope.output(scope.root, "report", "report.csv").read_bytes() == b"old"
    assert scope.preview(scope.root, "image.png").read_bytes() == b"old"


def test_retired_scope_cannot_publish_after_removal(tmp_path):
    store = NodeResultStore(tmp_path)
    owner = str(uuid4())
    scope = store.for_scope(owner)
    with scope.prepare() as temporary:
        work = Path(temporary)
        image = scope.output(work, "image", "result.fit")
        image.parent.mkdir(parents=True)
        image.write_bytes(b"result")
        store.retire(owner)
        with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
            scope.publish(work, files=(image,))
    with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
        with scope.prepare():
            pass
    assert not (scope.root / "outputs").exists()


def test_result_publication_retries_transient_windows_access_denied(tmp_path, monkeypatch):
    from astrophoto.storage import paths

    scope = NodeResultStore(tmp_path).for_scope(str(uuid4()))
    rename = Path.rename
    delays = []
    monkeypatch.setattr(paths.time, "sleep", delays.append)
    with scope.prepare() as temporary:
        work = Path(temporary)
        image = scope.output(work, "image", "result.fit")
        image.parent.mkdir(parents=True)
        image.write_bytes(b"result")

        def rename_after_release(source, target):
            if source == work / "outputs" and not delays:
                error = PermissionError("briefly locked")
                error.winerror = 5
                raise error
            return rename(source, target)

        monkeypatch.setattr(Path, "rename", rename_after_release)
        scope.publish(work, files=(image,))

    assert delays == [0.05]
    assert scope.output(scope.root, "image", "result.fit").read_bytes() == b"result"


def _publish_version(scope, version):
    with scope.prepare() as temporary:
        work = Path(temporary)
        output = scope.output(work / "version", "result", "image.fit")
        output.parent.mkdir(parents=True)
        output.write_bytes(b"full-size data")
        installed = scope.publish_version(work, version)
    return scope.output(installed, "result", "image.fit")


@pytest.mark.parametrize("cleanup", ["discard", "clear", "retire", "recover"])
def test_formal_results_survive_concurrent_cleanup_until_the_last_reader_exits(tmp_path, cleanup):
    store = NodeResultStore(tmp_path)
    owner, version = str(uuid4()), str(uuid4())
    scope = store.for_scope(owner)
    path = _publish_version(scope, version)
    key = "outputs/result/image.fit"
    with pytest.raises(StorageError, match="OUTPUT_NOT_FOUND"):
        with store.lease_version(owner, version, key):
            pass
    assert scope.mark_formal_version(version, key, expected_fingerprint=fingerprint(path.stat())) == path
    remove = {"discard": lambda: scope.discard_version(version), "clear": scope.clear,
              "retire": lambda: store.retire(owner), "recover": store.recover}[cleanup]
    with store.lease_version(owner, version, key) as leased:
        with store.lease_version(owner, version, key):
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(remove).result(timeout=5)
            assert leased.path.read_bytes() == b"full-size data"
            assert leased.fingerprint == tuple(fingerprint(path.stat()))
        assert path.exists()
    assert not path.exists()
    store.close()


def test_close_holds_formal_output_and_can_finish_after_reader_failure(tmp_path):
    store = NodeResultStore(tmp_path)
    owner, version = str(uuid4()), str(uuid4())
    scope = store.for_scope(owner)
    path = _publish_version(scope, version)
    key = "outputs/result/image.fit"
    scope.mark_formal_version(version, key, expected_fingerprint=fingerprint(path.stat()))
    with pytest.raises(ValueError, match="consumer failed"):
        with store.lease_version(owner, version, key):
            with pytest.raises(StorageError) as busy:
                store.close()
            assert busy.value.code == "STORAGE_BUSY"
            assert path.read_bytes() == b"full-size data"
            raise ValueError("consumer failed")
    store.close()
    assert not path.exists()


def test_formal_lease_rejects_content_replaced_after_publication(tmp_path):
    store = NodeResultStore(tmp_path)
    owner, version = str(uuid4()), str(uuid4())
    scope = store.for_scope(owner)
    path = _publish_version(scope, version)
    key = "outputs/result/image.fit"
    expected = fingerprint(path.stat())
    scope.mark_formal_version(version, key, expected_fingerprint=expected)
    path.write_bytes(b"touched externally")
    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        scope.mark_formal_version(version, key, expected_fingerprint=expected)
    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        with store.lease_version(owner, version, key):
            pass
