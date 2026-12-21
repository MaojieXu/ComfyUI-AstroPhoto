"""Real temporary files and the same cache lifecycle as host nodes."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from astrophoto.core.config.cache import CacheSettings
from astrophoto.services.nodes.cache import CacheNode, CanvasCache, CanvasSnapshot
from astrophoto.services.nodes.results import ResultInfo, SourceFile
from astrophoto.storage.media.reading import source_fingerprint


def snapshot(canvas="M31", title="Stretch", previous=None, node_type="Test"):
    return CanvasSnapshot(canvas=canvas, previous=previous, nodes=[CacheNode(name=title, id="1", type=node_type)])


@pytest.fixture
def cache(tmp_path, monkeypatch):
    # These lifecycle tests publish byte strings instead of FITS images.
    monkeypatch.setattr("astrophoto.services.nodes.results.reduced_fits_bytes", lambda source, factor: 5)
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


def test_reduced_cache_reuses_by_source_port_and_factor(cache, monkeypatch):
    cache.results.settings = CacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    calls = []

    def reduce(source, destination, factor):
        calls.append((source, destination, factor))
        destination.write_bytes(f"reduced:{factor}".encode())

    monkeypatch.setattr("astrophoto.services.nodes.results.reduce_fits", reduce)
    with cache.results.begin(1, "1", "output", "multi", 11, node_type="Test") as run:
        run.work.output("image", "image.fits").write_bytes(b"source")
        run.work.output("table", "table.fits").write_bytes(b"table")
    image, table = run.ref("image"), run.ref("table")
    used = cache.results.used
    with cache.results.acquire_reduced(image, 2) as path:
        assert path.read_bytes() == b"reduced:2"
        assert path.is_relative_to(cache.root / "M31" / "Stretch #1" / "reduced" / str(image.generation))
    assert cache.results.used == used + len(b"reduced:2")
    with cache.results.acquire_reduced(table, 2) as path:
        assert path.read_bytes() == b"reduced:2"
    assert cache.results.used == used + 2 * len(b"reduced:2")
    assert len(calls) == 2
    with cache.results.acquire_reduced(image, 2) as path:
        assert path.read_bytes() == b"reduced:2"
    assert len(calls) == 2
    with cache.results.acquire_reduced(image, 4) as path:
        assert path.read_bytes() == b"reduced:4"
    assert len(calls) == 3
    replacement = publish(cache, b"next")
    assert not list(cache.root.rglob("reduced"))
    assert cache.results.used == len(b"next")
    with cache.results.acquire_reduced(replacement, 2) as path:
        assert path.read_bytes() == b"reduced:2"
    assert len(calls) == 4


def test_reduced_cache_checks_source_identity_and_reference_chain(cache, monkeypatch):
    cache.results.settings = CacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    calls = 0

    def reduce(source, destination, factor):
        nonlocal calls
        calls += 1
        destination.write_bytes(source.read_bytes())

    monkeypatch.setattr("astrophoto.services.nodes.results.reduce_fits", reduce)
    assert (
        cache.sync(
            CanvasSnapshot(
                canvas="M31",
                previous=None,
                nodes=[
                    CacheNode(name="Stretch", id="1", type="Test"),
                    CacheNode(name="Wrapper", id="2", type="Test"),
                ],
            )
        ).canvas_id
        == 1
    )
    source_path = cache.root.parent / "source.fits"
    source_path.write_bytes(b"original")
    source_file = SourceFile(source_path, source_fingerprint(source_path))
    kind, refs = cache.results.publish_references(1, "1", "output", {"image": source_file}, {"image": ResultInfo()}, node_type="Test")
    assert kind == "output"
    wrapper_kind, wrapper_refs = cache.results.publish_references(
        1, "2", "output", {"image": refs[0]}, {"image": ResultInfo()}, node_type="Test"
    )
    assert wrapper_kind == "output"
    with cache.results.acquire_reduced(refs[0], 2) as path:
        assert path.read_bytes() == b"original"
    with cache.results.acquire_reduced(wrapper_refs[0], 2) as path:
        assert path.read_bytes() == b"original"
    assert calls == 1
    source_path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        with cache.results.acquire_reduced(wrapper_refs[0], 2):
            pytest.fail()
    assert not list(cache.root.rglob("reduced"))
    assert cache.results.used == 0


def test_reduced_cache_uses_leaf_kind_for_preview_reference(cache, monkeypatch):
    cache.results.settings = CacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    calls = []

    def reduce(source, destination, factor):
        calls.append(factor)
        destination.write_bytes(b"reduced")

    monkeypatch.setattr("astrophoto.services.nodes.results.reduce_fits", reduce)
    assert (
        cache.sync(
            CanvasSnapshot(
                canvas="M31",
                previous=None,
                nodes=[
                    CacheNode(name="Stretch", id="1", type="Test"),
                    CacheNode(name="Preview", id="2", type="Test"),
                ],
            )
        ).canvas_id
        == 1
    )
    output = publish(cache)
    kind, refs = cache.results.publish_references(
        1, "2", "preview", {"image": output}, {"image": ResultInfo()}, node_type="Test"
    )
    assert kind == "preview"
    preview = refs[0]
    with cache.results.acquire_with_info(preview, formal=False) as (_, outer_kind, _):
        assert outer_kind == "preview"
    with cache.results.acquire_reduced(preview, 2) as first:
        assert first.read_bytes() == b"reduced"
    expected = cache.root / "M31" / "Stretch #1" / "reduced" / str(output.generation) / "image" / "2.fits"
    assert expected.is_file()
    with cache.results.acquire_reduced(preview, 2) as second:
        assert second == expected
    assert calls == [2]


def test_reduced_lease_survives_replacement_and_migration_cleans(cache, monkeypatch):
    cache.results.settings = CacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    monkeypatch.setattr(
        "astrophoto.services.nodes.results.reduce_fits", lambda source, destination, factor: destination.write_bytes(b"reduced")
    )
    ref = publish(cache, b"first")
    with cache.results.acquire_reduced(ref, 2) as reduced:
        replacement = publish(cache, b"second")
        assert reduced.read_bytes() == b"reduced"
        assert cache.results.used == len(b"first") + len(b"second") + len(b"reduced")
    assert not reduced.exists()
    assert cache.results.used == len(b"second")
    with cache.results.acquire_reduced(replacement, 2):
        pass
    assert cache.sync(snapshot("M42", "Moved", "M31")).canvas_id == 1
    moved = cache.root / "M42" / "Moved #1" / "reduced" / str(replacement.generation) / "image" / "2.fits"
    assert moved.is_file()
    assert cache.results.used == len(b"second") + len(b"reduced")
    with ThreadPoolExecutor(max_workers=1) as worker:
        with cache.results.acquire_reduced(replacement, 2):
            closed = worker.submit(cache.discard, "M42")
            with cache.results.lock:
                assert cache.results.lock.wait_for(lambda: (1, "1") not in cache.results.nodes, timeout=2)
            assert not closed.done()
        closed.result(timeout=2)
    assert cache.results.used == 0
    assert not (cache.root / "M42").exists()


def test_reduced_budget_evicts_idle_entries_and_rejects_overflow(cache, monkeypatch):
    cache.results.settings = CacheSettings(cache_limit_bytes=8, minimum_free_bytes=0)
    ref = publish(cache, b"one")
    monkeypatch.setattr(
        "astrophoto.services.nodes.results.reduce_fits", lambda source, destination, factor: destination.write_bytes(b"12345")
    )
    with cache.results.acquire_reduced(ref, 2) as path:
        assert path.read_bytes() == b"12345"
    assert not list(cache.root.rglob("temp"))
    assert cache.results.used == 8
    with cache.results.acquire_reduced(ref, 4) as path:
        assert path.read_bytes() == b"12345"
    assert cache.results.used == 8
    assert len(list((cache.root / "M31" / "Stretch #1" / "reduced").rglob("*.fits"))) == 1
    monkeypatch.setattr("astrophoto.services.nodes.results.reduced_fits_bytes", lambda source, factor: 6)
    monkeypatch.setattr("astrophoto.services.nodes.results.reduce_fits", lambda *args: pytest.fail("Over-budget reduction started"))
    with pytest.raises(OSError, match="Insufficient"):
        with cache.results.acquire_reduced(ref, 8):
            pytest.fail()
    assert cache.results.used == len(b"one")
    assert not list(cache.root.rglob("reduced"))
    assert not list(cache.root.rglob("temp"))


def test_reduced_computation_does_not_hold_cache_lock(cache, monkeypatch):
    cache.results.settings = CacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    ref = publish(cache, b"source")

    def reduce(source, destination, factor):
        def probe_lock():
            acquired = cache.results.lock.acquire(timeout=1)
            if acquired:
                cache.results.lock.release()
            return acquired

        with ThreadPoolExecutor(max_workers=1) as probe:
            acquired = probe.submit(probe_lock).result(timeout=2)
        assert acquired
        destination.write_bytes(b"reduced")

    monkeypatch.setattr("astrophoto.services.nodes.results.reduce_fits", reduce)
    with cache.results.acquire_reduced(ref, 2) as path:
        assert path.read_bytes() == b"reduced"
