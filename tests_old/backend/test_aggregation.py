from pathlib import Path

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.storage.aggregation import aggregate
from astrophoto.app import AstroPhotoRuntime


def test_aggregate_copies_mixed_inputs_without_recursing_or_overwriting(tmp_path):
    first, second, destination = (tmp_path / name for name in ("first", "second", "work"))
    for folder in (first, second, destination):
        folder.mkdir()
    (first / "image.fit").write_bytes(b"first")
    (first / "image_2.fit").write_bytes(b"reserved")
    (second / "image.fit").write_bytes(b"second")
    (first / "nested").mkdir()
    (first / "nested" / "ignored.fit").write_bytes(b"nested")
    updates = []
    lease, mapping = aggregate([first, second / "image.fit"], destination,
                               progress=lambda done, total: updates.append((done, total)))
    try:
        output = Path(lease.name)
        assert sorted(path.name for path in output.iterdir()) == ["image.fit", "image_2.fit", "image_3.fit"]
        assert [Path(target).read_bytes() for _, target in mapping] == [b"first", b"reserved", b"second"]
        assert (second / "image.fit").read_bytes() == b"second"
        assert updates[-1] == (3, 3)
    finally:
        lease.cleanup()
    assert not output.exists()


def test_aggregate_cleans_partial_directory_on_interruption(tmp_path):
    source = tmp_path / "image.fit"
    source.write_bytes(b"data")
    destination = tmp_path / "work"
    destination.mkdir()

    def interrupt():
        raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        aggregate([source], destination, checkpoint=interrupt)
    assert list(destination.iterdir()) == []


def test_aggregate_rejects_missing_input(tmp_path):
    with pytest.raises(StorageError):
        aggregate([tmp_path / "missing.fit"], tmp_path)


def test_aggregate_rejects_source_changed_after_copy(tmp_path):
    source = tmp_path / "image.fit"
    source.write_bytes(b"original")
    destination = tmp_path / "work"
    destination.mkdir()

    def change_source(_done, _total):
        source.write_bytes(b"changed content")

    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        aggregate([source], destination, progress=change_source)
    assert list(destination.iterdir()) == []


def test_aggregate_preserves_copy_failure_when_cleanup_also_fails(tmp_path, monkeypatch, caplog):
    source = tmp_path / "image.fit"
    source.write_bytes(b"data")
    destination = tmp_path / "work"
    destination.mkdir()
    staged = destination / "staged"
    staged.mkdir()

    class FailedLease:
        name = str(staged)

        def cleanup(self):
            raise OSError("cleanup failed")

    def fail_copy(*_args):
        raise StorageError("SOURCE_CHANGED")

    monkeypatch.setattr("astrophoto.storage.aggregation.TemporaryDirectory", lambda **_kwargs: FailedLease())
    monkeypatch.setattr("astrophoto.storage.aggregation.stage_copy", fail_copy)
    with pytest.raises(StorageError) as caught:
        aggregate([source], destination)
    assert caught.value.code == "SOURCE_CHANGED"
    assert "Could not clean up failed aggregation directory" in caplog.text
    assert "cleanup failed" in caplog.text


def test_scratch_preserves_body_failure_when_cleanup_also_fails(tmp_path, monkeypatch, caplog):
    from tempfile import TemporaryDirectory

    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})

    class FailedCleanup(TemporaryDirectory):
        def cleanup(self):
            super().cleanup()
            raise OSError("scratch cleanup failed")

    try:
        with monkeypatch.context() as patch:
            patch.setattr("astrophoto.storage.cache.TemporaryDirectory", FailedCleanup)
            with pytest.raises(StorageError) as caught:
                with storage.cache.scratch(4, prefix="aggregate-", files=("mapping.json",), tree="files"):
                    raise StorageError("SOURCE_CHANGED")
        assert caught.value.code == "SOURCE_CHANGED"
        assert "scratch cleanup failed" in caplog.text
        assert storage.cache._scratch_bytes == 0
        with monkeypatch.context() as patch:
            patch.setattr("astrophoto.storage.cache.TemporaryDirectory", FailedCleanup)
            with pytest.raises(OSError, match="scratch cleanup failed"):
                with storage.cache.scratch(4, prefix="aggregate-", files=("mapping.json",), tree="files"):
                    pass
        assert storage.cache._scratch_bytes == 0

        def fail_owner(*_args, **_kwargs):
            raise StorageError("RECOVERY_REQUIRED")

        with monkeypatch.context() as patch:
            patch.setattr("astrophoto.storage.cache.TemporaryDirectory", FailedCleanup)
            patch.setattr("astrophoto.storage.cache.write_json_atomically", fail_owner)
            with pytest.raises(StorageError) as caught:
                with storage.cache.scratch(4, prefix="aggregate-", files=("mapping.json",), tree="files"):
                    pytest.fail("scratch initialization should fail")
        assert caught.value.code == "RECOVERY_REQUIRED"
        assert storage.cache._scratch_bytes == 0
    finally:
        storage.close()


def test_session_cache_cleanup_propagates_internal_storage_error(tmp_path, monkeypatch):
    from astrophoto.core.errors import StorageError

    storage = AstroPhotoRuntime.initialize(tmp_path / 'data', {})
    original = storage.cache._clear_owned_entries
    storage.cache.session_path = tmp_path
    def fail(*_args):
        raise StorageError('INTERNAL_STORAGE_ERROR')
    try:
        monkeypatch.setattr(storage.cache, '_clear_owned_entries', fail)
        with pytest.raises(StorageError) as error:
            storage.cache.clear_after_session()
        assert error.value.code == 'INTERNAL_STORAGE_ERROR'
    finally:
        monkeypatch.setattr(storage.cache, '_clear_owned_entries', original)
        storage.cache.session_path = None
        storage.close()


def test_aggregate_copies_a_file_reached_twice_only_once(tmp_path):
    folder, destination = tmp_path / "frames", tmp_path / "work"
    folder.mkdir()
    destination.mkdir()
    (folder / "one.fit").write_bytes(b"one")
    (folder / "two.fit").write_bytes(b"two")

    # The folder already contains one.fit; passing it again must not copy it twice.
    lease, mapping = aggregate([folder, folder / "one.fit"], destination)
    try:
        output = Path(lease.name)
        assert sorted(path.name for path in output.iterdir()) == ["one.fit", "two.fit"]
        assert [Path(target).name for _, target in mapping] == ["one.fit", "two.fit"]
    finally:
        lease.cleanup()

