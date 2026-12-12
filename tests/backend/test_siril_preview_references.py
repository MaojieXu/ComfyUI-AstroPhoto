from threading import Event
from types import SimpleNamespace

import pytest

from astrophoto_software.siril import previews


def test_preview_invalidates_when_reference_changes(tmp_path, monkeypatch):
    source = tmp_path / 'source.fit'
    reference = tmp_path / 'reference.fit'
    source.write_bytes(b'source')
    reference.write_bytes(b'reference')
    monkeypatch.setattr(previews.locations, 'resolve_input', lambda _runtime, value: (None, value))
    service = SimpleNamespace(runtime=object())
    revision = lambda path: [str(v) for v in previews.manager.fingerprint(previews.manager.source_stat(path))]
    job = SimpleNamespace(asset=source, values={'reference_path': reference}, result={'reference_revision': revision(reference)})
    expected = revision(source)
    assert previews.PreviewService._current_source_matches(service, job, expected)
    reference.write_bytes(b'changed reference data')
    assert not previews.PreviewService._current_source_matches(service, job, expected)


def test_shared_source_thumbnail_survives_one_cancelled_reader(tmp_path, monkeypatch):
    source = tmp_path / "source.fit"
    started = Event()
    release = Event()
    reads = []

    def inspect(path, *, thumbnail, longest_edge):
        assert (path, thumbnail, longest_edge) == (source, True, 1024)
        reads.append(len(reads) + 1)
        started.set()
        assert release.wait(5)
        return SimpleNamespace(revision=(reads[-1],)), f"preview-{reads[-1]}".encode()

    monkeypatch.setattr(previews.fits, "inspect_fits", inspect)
    service = previews.PreviewService(None, None)
    try:
        first = previews.PreviewJob("first", "owner-a", str(source), {})
        second = previews.PreviewJob("second", "owner-b", str(source), {})
        key = (source, (1,), 1024)
        first_thumbnail = service._attach_thumbnail(first, key)
        assert started.wait(5)
        second_thumbnail = service._attach_thumbnail(second, key)
        assert first_thumbnail is second_thumbnail

        first.stop.set()
        service._release_thumbnail(first_thumbnail)
        release.set()
        assert second_thumbnail.result(timeout=5) == b"preview-1"
        service._thumbnail_worker.submit(lambda: None).result(timeout=5)
        assert first.before_png is None
        assert second.before_png == b"preview-1"
        assert reads == [1]
        assert service._source_thumbnail(key).result(timeout=5) == b"preview-1"

        with pytest.raises(previews.errors.StorageError) as error:
            service._source_thumbnail((source, (3,), 1024)).result(timeout=5)
        assert error.value.code == "SOURCE_CHANGED"
        assert service._source_thumbnail((source, (3,), 1024)).result(timeout=5) == b"preview-3"
    finally:
        release.set()
        service.shutdown()
