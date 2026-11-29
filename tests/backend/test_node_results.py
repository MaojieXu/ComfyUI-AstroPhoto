from pathlib import Path
from uuid import uuid4

import pytest

from astrophoto.storage.node_results import NodeResultStore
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
