"""Real temporary files and the same cache lifecycle as host nodes."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from astrophoto.core.config.cache import CacheSettings
from astrophoto.services.nodes.cache import CacheNode, CanvasCache, CanvasSnapshot


def snapshot(canvas="M31", title="Stretch", previous=None, node_type="Test"):
    return CanvasSnapshot(canvas=canvas, previous=previous, nodes=[CacheNode(name=title, id="1", type=node_type)])


@pytest.fixture
def cache(tmp_path):
    service = CanvasCache(tmp_path, CacheSettings(cache_limit_bytes=12, minimum_free_bytes=0))
    service.start(frozenset({"Test", "New"}))
    assert service.sync(snapshot()).canvas_id == 1
    yield service
    service.close()
    assert not service.root.exists()


def publish(cache, value=b"one", kind="output", canvas=1):
    with cache.results.begin(canvas, "1", kind, value, len(value), node_type="Test") as run:
        run.work.output("image", "images/file.fits").write_bytes(value)
        (run.work.root / "scratch").touch()
    return run.ref("image")


def test_private_run_and_multifile_failure(cache):
    path = cache.root / "M31" / "Stretch #1"
    assert not list(path.iterdir())
    first = publish(cache)
    with pytest.raises(ValueError, match="Missing"):
        with cache.results.begin(1, "1", "output", b"bad", 5, node_type="Test") as run:
            run.work.output("image", "image.fits").write_bytes(b"bad")
            run.work.output("table", "stars.csv")
    assert not (path / "temp").exists()
    assert not list(path.rglob("scratch"))
    with cache.results.acquire(first) as old:
        assert old.read_bytes() == b"one"
        with cache.results.begin(1, "1", "output", b"two", 6, node_type="Test") as run:
            run.work.output("image", "image.fits").write_bytes(b"two")
            run.work.output("table", "stars.csv").write_bytes(b"csv")
        assert old.exists()
        with cache.results.acquire(run.ref("table")) as table:
            assert table.read_bytes() == b"csv"
    assert not old.exists()
    assert cache.results.used == 6
    with pytest.raises(RuntimeError, match="Stale"):
        with cache.results.acquire(first):
            pytest.fail()


def test_rename_reopen_and_replace(cache):
    ref = publish(cache)
    assert cache.sync(snapshot("M42", "Crop", "M31")).canvas_id == 1
    with cache.results.acquire(ref) as path:
        assert path.is_relative_to(cache.root / "M42" / "Crop #1")
    cache.sync(snapshot("M42", "Crop", node_type="New"))
    assert not path.exists()
    assert cache.results.used == 0
    cache.discard("M42")
    assert cache.sync(snapshot("M42")).canvas_id != 1
    with pytest.raises(RuntimeError, match="unavailable"):
        cache.results.view(1, "1", b"one", "image", node_type="Test")


def test_scopes_fingerprints_and_lost_output(cache):
    results = cache.results
    assert cache.sync(snapshot("M42")).canvas_id == 2
    stamp = results.fingerprint(1, "1", "output", "A", node_type="Test")
    ref = publish(cache)
    assert results.fingerprint(1, "1", "output", "A", node_type="Test") == stamp
    assert results.fingerprint(2, "1", "output", "A", node_type="Test") != stamp
    with results.acquire(ref) as path:
        path.unlink()
    assert results.fingerprint(1, "1", "output", "A", node_type="Test") != stamp
    assert results.view(1, "1", b"one", "image", node_type="Test") is None
    publish(cache)
    results.fingerprint(1, "1", "output", "B", node_type="Test")
    assert results.fingerprint(1, "1", "output", "A", node_type="Test") != stamp


def test_preview_isolation_and_budget(cache):
    preview = publish(cache, kind="preview")
    stamp = cache.results.fingerprint(1, "1", "preview", "preview inputs", node_type="Test")
    assert cache.results.view(1, "1", b"one", "image", node_type="Test") == preview
    with pytest.raises(RuntimeError, match="incompatible"):
        with cache.results.acquire(preview):
            pytest.fail()
    formal = publish(cache)
    assert cache.results.view(1, "1", b"one", "image", node_type="Test") == formal
    with cache.results.acquire(preview, formal=False):
        with pytest.raises(OSError, match="Insufficient"):
            publish(cache, b"1234567")
    with pytest.raises(OSError, match="Insufficient"):
        publish(cache, b"1234567890")
    assert not list(cache.root.rglob("preview/*"))
    assert cache.results.fingerprint(1, "1", "preview", "preview inputs", node_type="Test") != stamp
    with pytest.raises(RuntimeError, match="Stale"):
        cache.results.describe(preview.canvas_id, preview.node_id, preview.generation, preview.port)
    assert cache.results.view(1, "1", b"one", "image", node_type="Test") == formal
    assert cache.results.used == 3
    with pytest.raises(OSError, match="Insufficient"):
        with cache.results.begin(1, "1", "output", "big", 1, node_type="Test") as run:
            run.work.output("image", "data").write_bytes(b"1234567890")
    assert cache.results.used == 3


def test_delete_while_writing(cache):
    results = cache.results
    with ThreadPoolExecutor(max_workers=1) as worker:
        with pytest.raises(RuntimeError, match="removed"):
            with results.begin(1, "1", "output", None, 1, node_type="Test") as run:
                run.work.output("image", "file").touch()
                closed = worker.submit(cache.discard, "M31")
                assert run.cancelled.wait(timeout=2)
                assert not closed.done()
        closed.result(timeout=2)
    assert not (cache.root / "M31").exists()


def test_free_space_and_path_boundary(cache, monkeypatch):
    monkeypatch.setattr("astrophoto.services.nodes.results.disk_usage", lambda path: type("Usage", (), {"free": 1}))
    with pytest.raises(OSError, match="Insufficient"):
        publish(cache)
    with pytest.raises(ValueError):
        with cache.results.begin(1, "1", "output", None, 1, node_type="Test") as run:
            run.work.output("image", "../outside")
    assert not list(cache.root.rglob("temp"))
