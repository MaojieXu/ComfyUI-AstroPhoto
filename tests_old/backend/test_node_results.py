import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.storage.node_results import NodeResultStore, node_scope
from astrophoto.storage.manager import fingerprint
from astrophoto.core.errors import StorageError
from astrophoto.storage import cache
from astrophoto.storage.runtime import StorageRuntime


def test_tab_cache_creates_output_ports_on_publication_and_clears_on_shutdown(tmp_path):
    store = NodeResultStore(tmp_path)
    page, tab = str(uuid4()), str(uuid4())
    store.sync_page(page, 1, {tab: ["1"]})
    scope = store.for_scope(f"tab-{tab}/node-1")
    assert scope.root.is_dir()
    assert list(scope.root.iterdir()) == []
    with scope.prepare() as temporary:
        stage = Path(temporary)
        result = scope.output(stage, "image", "result.fit")
        result.parent.mkdir(parents=True)
        result.write_bytes(b"result")
        scope.publish(stage, files=(result,))
    assert (scope.root / "outputs/image/result.fit").read_bytes() == b"result"
    assert not (scope.root / "outputs/report").exists()
    store.close()
    assert not scope.root.parent.exists()


def test_closed_tab_metadata_is_released_and_late_producers_are_rejected(tmp_path):
    store = NodeResultStore(tmp_path)
    for _ in range(100):
        page, tab = str(uuid4()), str(uuid4())
        scope = f"tab-{tab}/node-1"
        store.sync_page(page, 1, {tab: ["1"]})
        with store.use(scope):
            store.close_page(page)
            assert scope in store.retired
            with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
                store.check_active(scope)
            with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
                store.sync_page(str(uuid4()), 1, {tab: ["1"]})
        assert scope not in store.retired
        with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
            store.check_active(scope)
    assert not store._tab_owners
    assert not store._tab_nodes
    assert not store._page_revisions
    assert not store.retired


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


def test_retiring_a_scope_removes_its_empty_workflow_directory(tmp_path):
    from astrophoto.storage.node_results import node_scope

    store = NodeResultStore(tmp_path)
    owner = node_scope("workflow-a", "9")
    scope = store.for_scope(owner)
    with scope.prepare() as temporary:
        work = Path(temporary)
        image = scope.output(work, "image", "result.fit")
        image.parent.mkdir(parents=True)
        image.write_bytes(b"result")
        scope.publish(work, files=(image,))
    sibling = store.for_scope(node_scope("workflow-a", "10"))
    with sibling.prepare():
        pass

    store.retire(owner)

    assert not scope.root.exists()
    assert sibling.root.parent.is_dir()
    store.retire(sibling.scope)
    assert not sibling.root.parent.exists()


def test_result_publication_retries_transient_windows_access_denied(tmp_path, monkeypatch):
    from astrophoto.core import paths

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


def _publish_result(scope, contents):
    with scope.prepare() as temporary:
        output = scope.output(Path(temporary), "image", "result.fit")
        output.parent.mkdir(parents=True)
        output.write_bytes(contents)
        scope.publish(Path(temporary), files=(output,))
    return scope.output(scope.root, "image", "result.fit")


def test_normal_close_clears_every_node_result_and_next_open_starts_empty(tmp_path):
    data = tmp_path / "data"
    original = tmp_path / "originals" / "source.fit"
    original.parent.mkdir()
    original.write_bytes(b"source frame")
    runtime = AstroPhotoRuntime.initialize(data, {})
    managed = []
    try:
        scopes = [runtime.node_results.for_scope(node_scope("workflow-a", "1")),
                  runtime.node_results.for_scope(node_scope("workflow-b", "2")),
                  runtime.node_results.for_scope(str(uuid4()))]
        for index, scope in enumerate(scopes):
            result = _publish_result(scope, f"result {index}".encode())
            result_id = str(uuid4())
            runtime.library.collect_node_result(result, result_id=result_id,
                                                expected_fingerprint=fingerprint(result.stat()),
                                                checkpoint=lambda: None)
            managed.append((result_id, runtime.assets.resolve_asset(result_id), f"result {index}".encode()))
        cache_root = data / "runtime/cache"
        unrelated = cache_root / "notes.txt"
        unrelated.write_bytes(b"unrelated content")
    finally:
        runtime.close()

    for name in ("wf-workflow-a", "wf-workflow-b", "explicit"):
        assert not (cache_root / name).exists()
    assert (cache_root / ".astrophoto-cache.json").is_file()
    assert unrelated.read_bytes() == b"unrelated content"
    assert original.read_bytes() == b"source frame"
    for _, asset, contents in managed:
        assert asset.read_bytes() == contents

    reopened = AstroPhotoRuntime.initialize(data, {}, recover_cache=True)
    try:
        assert not (cache_root / "wf-workflow-a").exists()
        for result_id, asset, contents in managed:
            assert reopened.assets.resolve_asset(result_id) == asset
            assert asset.read_bytes() == contents
        rerun = reopened.node_results.for_scope(node_scope("workflow-a", "1"))
        assert _publish_result(rerun, b"rerun result").read_bytes() == b"rerun result"
    finally:
        reopened.close()
    assert not (cache_root / "wf-workflow-a").exists()


def test_close_refuses_to_clear_a_node_result_that_is_still_being_read(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    owner, version = str(uuid4()), str(uuid4())
    scope = runtime.node_results.for_scope(owner)
    with scope.prepare() as temporary:
        output = scope.output(Path(temporary) / "version", "result", "image.fit")
        output.parent.mkdir(parents=True)
        output.write_bytes(b"full-size data")
        installed = scope.publish_version(Path(temporary), version)
    key = "outputs/result/image.fit"
    path = installed / key
    scope.mark_formal_version(version, key, expected_fingerprint=fingerprint(path.stat()))

    with runtime.node_results.lease_version(owner, version, key) as leased:
        with pytest.raises(StorageError) as busy:
            runtime.close()
        assert busy.value.code == "STORAGE_BUSY"
        assert leased.path.read_bytes() == b"full-size data"
    runtime.close()
    assert not scope.root.exists()


def test_open_clears_node_results_left_by_an_abnormal_exit(tmp_path):
    root = tmp_path / "data"
    child = """
import os
import sys
from pathlib import Path
from uuid import uuid4
from astrophoto.app import AstroPhotoRuntime
from astrophoto.storage.node_results import node_scope

root = Path(sys.argv[1])
runtime = AstroPhotoRuntime.initialize(root, {})

def publish(scope):
    with scope.prepare() as temporary:
        output = scope.output(Path(temporary), "image", "result.fit")
        output.parent.mkdir(parents=True)
        output.write_bytes(b"abandoned result")
        scope.publish(Path(temporary), files=(output,))

for workflow, node in (("workflow-a", "1"), ("workflow-b", "2")):
    publish(runtime.node_results.for_scope(node_scope(workflow, node)))
publish(runtime.node_results.for_scope(str(uuid4())))
staged = runtime.node_results.for_scope(node_scope("workflow-a", "1")).root / "working-abandoned"
staged.mkdir()
(staged / "partial.fit").write_bytes(b"partial staging")
(root / "runtime/cache/notes.txt").write_bytes(b"unrelated content")
os._exit(77)
"""
    # The host process dies without shutdown, so only the cached files remain.
    crashed = subprocess.run([sys.executable, "-c", child, str(root)], timeout=60)
    assert crashed.returncode == 77

    cache_root = root / "runtime/cache"
    assert (cache_root / "wf-workflow-a").is_dir() and (cache_root / "wf-workflow-b").is_dir()
    assert any((cache_root / "explicit").iterdir())
    reopened = AstroPhotoRuntime.initialize(root, {}, recover_cache=True)
    try:
        assert not (cache_root / "wf-workflow-a").exists()
        assert not (cache_root / "wf-workflow-b").exists()
        assert not (cache_root / "explicit").exists()
        assert (cache_root / "notes.txt").read_bytes() == b"unrelated content"
        assert _publish_result(reopened.node_results.for_scope(node_scope("workflow-a", "1")),
                               b"new result").read_bytes() == b"new result"
    finally:
        reopened.close()


def test_node_cache_budget_preserves_previous_result_and_releases_failed_staging(tmp_path, monkeypatch):
    runtime = StorageRuntime.initialize(tmp_path, {})
    load_settings = cache.load_storage_settings

    def small_budget(root):
        settings = load_settings(root)
        settings["cache"]["max_size_gb"] = 8 / 1024**3
        return settings

    monkeypatch.setattr(cache, "load_storage_settings", small_budget)
    scope = runtime.node_results.for_scope(str(uuid4()))

    def write_result(work, data):
        result = scope.output(Path(work), "image", "result.fit")
        result.parent.mkdir(parents=True)
        result.write_bytes(data)
        return result

    try:
        runtime.cache.store("previews", b"abc")
        with scope.prepare() as temporary:
            result = write_result(temporary, b"old")
            scope.publish(Path(temporary), files=(result,))
        with scope.prepare() as temporary:
            result = write_result(temporary, b"new")
            assert runtime.cache.status(small_budget(tmp_path))["used_bytes"] == 9
            with pytest.raises(StorageError) as caught:
                scope.publish(Path(temporary), files=(result,))
            assert caught.value.code == "CACHE_LIMIT_EXCEEDED"
        assert scope.output(scope.root, "image", "result.fit").read_bytes() == b"old"
        assert runtime.cache.status(small_budget(tmp_path))["used_bytes"] == 6
        with scope.prepare() as temporary:
            result = write_result(temporary, b"ok")
            scope.publish(Path(temporary), files=(result,))
        assert scope.output(scope.root, "image", "result.fit").read_bytes() == b"ok"
        assert runtime.cache.status(small_budget(tmp_path))["used_bytes"] == 5
    finally:
        runtime.close()


def test_external_writer_exceeding_cache_budget_fails_at_publish_and_keeps_old_result(tmp_path, monkeypatch):
    runtime = StorageRuntime.initialize(tmp_path, {})
    load_settings = cache.load_storage_settings

    def small_budget(root):
        settings = load_settings(root)
        settings["cache"]["max_size_gb"] = 8 / 1024**3
        return settings

    monkeypatch.setattr(cache, "load_storage_settings", small_budget)
    scope = runtime.node_results.for_scope(str(uuid4()))
    try:
        old = _publish_result(scope, b"old")
        with scope.prepare() as temporary:
            output = scope.output(Path(temporary), "image", "result.fit")
            output.parent.mkdir(parents=True)
            subprocess.run(
                [sys.executable, "-c", "from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(b'x' * 6)",
                 str(output)],
                check=True,
                timeout=30,
            )
            assert runtime.cache.status(small_budget(tmp_path))["used_bytes"] == 9
            with pytest.raises(StorageError) as failure:
                scope.publish(Path(temporary), files=(output,))
            assert failure.value.code == "CACHE_LIMIT_EXCEEDED"
        assert old.read_bytes() == b"old"
        assert runtime.cache.status(small_budget(tmp_path))["used_bytes"] == 3
    finally:
        runtime.close()
