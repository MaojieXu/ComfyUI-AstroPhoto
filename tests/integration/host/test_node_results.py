"""Real temporary files and the same cache lifecycle as host nodes."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.services.nodes.cache import CacheNode, CanvasCache, CanvasSnapshot
from astrophoto.services.nodes.preview.frames import WorkingFrame
from astrophoto.services.nodes.results import ResultInfo, SourceFile
from astrophoto.storage.media.reading import read_source_fingerprint


def snapshot(canvas="M31", title="Stretch", previous=None, node_type="Test"):
    return CanvasSnapshot(canvas=canvas, previous=previous, nodes=[CacheNode(name=title, id="1", type=node_type)])


@pytest.fixture
def cache(tmp_path, monkeypatch):
    # These lifecycle tests publish byte strings instead of FITS images.
    monkeypatch.setattr("astrophoto.services.nodes.results.inspect_input", lambda path: (WorkingFrame(path, (1, 1), None), 5))
    service = CanvasCache(tmp_path, RuntimeCacheSettings(cache_limit_bytes=12, minimum_free_bytes=0))
    service.start(frozenset({"Test", "New"}))
    assert service.sync(snapshot()).canvas_id == 1
    yield service
    service.close()
    assert not service.root.exists()


def publish(cache, value=b"one", kind="output", canvas=1):
    with cache.results.begin(canvas, "1", kind, value, len(value), node_type="Test") as run:
        run.work.allocate_output_file_path("image", "images/file.fits").write_bytes(value)
        (run.work.stage_directory_path / "scratch").touch()
    return run.ref("image")


def test_native_display_sample_bounds_and_lease(cache):
    from types import SimpleNamespace

    import numpy as np

    from astrophoto.api.routes.node_preview import AstroPhotoError, NodeRenderRequest, _render

    data = np.zeros((1, 3, 5, 3), np.float32)
    data[0, -1, -1] = [-0.2, 0.5, 1.3]
    data.flags.writeable = False
    tensor = SimpleNamespace(detach=lambda: SimpleNamespace(numpy=lambda: data))
    with cache.results.image_writer(1, "1", "preview", "Test") as (_, publish_image):
        first = publish_image("image", tensor, ResultInfo(), None)
    source = dict(canvas_id=1, node_id="1", generation=first.generation, port="image")

    def read(level, viewport):
        request = NodeRenderRequest.model_validate(dict(source=source, mode="none", linked=True, level=level, viewport=viewport))
        return _render(cache, request)

    frame, headers = read(0, [4, 2, 1, 1])
    assert bytes(frame.data) == bytes([0, 128, 255])
    np.testing.assert_array_equal(np.array(headers["X-AstroPhoto-Sample"].split(","), np.float32), data[0, -1, -1])
    reduced, headers = read(1, [2, 1, 1, 1])
    assert "X-AstroPhoto-Sample" not in headers
    assert reduced.width == reduced.height == 1
    with pytest.raises(AstroPhotoError):
        read(1, [3, 1, 1, 1])
    for level, viewport in [(7, [0, 0, 1, 1]), (1, [2, 2])]:
        with pytest.raises(ValueError):
            read(level, viewport)
    with cache.results.image_writer(1, "1", "preview", "Test") as (_, publish_image):
        publish_image("image", tensor, ResultInfo(), None)
    with pytest.raises(AstroPhotoError):
        read(1, [2, 1, 1, 1])


def test_native_image_has_no_path_and_pins_a_single_generation(cache):
    import numpy as np

    class Tensor:
        def detach(self):
            return self

        def numpy(self):
            return np.ones((1, 2, 3, 1), dtype=np.float32)

    results = cache.results
    tensor = Tensor()
    with results.image_writer(1, "1", "preview", "Test") as (_, publish_image):
        first = publish_image("image", tensor, ResultInfo(), None)
    assert results.image_ref(1, "1", 0, tensor, formal=False) == first
    with pytest.raises(RuntimeError, match="Stale"):
        results.image_ref(1, "1", 0, tensor, formal=True)
    with pytest.raises(ValueError, match="no file path"), results.acquire(first, formal=False):
        pytest.fail()
    with results.observe_image(first) as (frame, kind, _):
        results.display_cache.put((first.generation,), np.zeros(10, dtype=np.uint8))
        with results.image_writer(1, "1", "preview", "Test") as (_, publish_image):
            second = publish_image("image", Tensor(), ResultInfo(), None)
        assert results.display_cache.used == 0
        assert frame.data.shape == (2, 3) and kind == "preview"
        assert second.generation > first.generation
        with pytest.raises(RuntimeError, match="Stale"), results.observe_image(first):
            pytest.fail()
    assert results.used == 0


def test_private_run_and_multifile_failure(cache):
    path = cache.root / "M31" / "Stretch #1"
    assert not list(path.iterdir())
    first = publish(cache)
    with pytest.raises(ValueError, match="Missing"):
        with cache.results.begin(1, "1", "output", b"bad", 5, node_type="Test") as run:
            run.work.allocate_output_file_path("image", "image.fits").write_bytes(b"bad")
            run.work.allocate_output_file_path("table", "stars.csv")
    assert not (path / "temp").exists()
    assert not list(path.rglob("scratch"))
    with cache.results.acquire(first) as old:
        assert old.read_bytes() == b"one"
        with cache.results.begin(1, "1", "output", b"two", 6, node_type="Test") as run:
            run.work.allocate_output_file_path("image", "image.fits").write_bytes(b"two")
            run.work.allocate_output_file_path("table", "stars.csv").write_bytes(b"csv")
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
            run.work.allocate_output_file_path("image", "data").write_bytes(b"1234567890")
    assert cache.results.used == 3


def test_delete_while_writing(cache):
    results = cache.results
    with ThreadPoolExecutor(max_workers=1) as worker:
        with pytest.raises(RuntimeError, match="removed"):
            with results.begin(1, "1", "output", None, 1, node_type="Test") as run:
                run.work.allocate_output_file_path("image", "file").touch()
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
            run.work.allocate_output_file_path("image", "../outside")
    assert not list(cache.root.rglob("temp"))


def test_working_cache_reuses_by_source_version_and_port(cache, monkeypatch):
    cache.results.settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    calls = []

    def convert(source, destination):
        calls.append((source, destination))
        destination.write_bytes(b"working")

    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", convert)
    with cache.results.begin(1, "1", "output", "multi", 11, node_type="Test") as run:
        run.work.allocate_output_file_path("image", "image.fits").write_bytes(b"source")
        run.work.allocate_output_file_path("table", "table.fits").write_bytes(b"table")
    image, table = run.ref("image"), run.ref("table")
    used = cache.results.used
    with cache.results.acquire_working(image, formal=False) as (path, _, _):
        assert path.read_bytes() == b"working"
        assert path.is_relative_to(cache.root / "M31" / "Stretch #1" / "working" / str(image.generation))
    assert cache.results.used == used + len(b"working")
    with cache.results.acquire_working(table, formal=False) as (path, _, _):
        assert path.read_bytes() == b"working"
    assert cache.results.used == used + 2 * len(b"working")
    assert len(calls) == 2
    with cache.results.acquire_working(image, formal=False) as (path, _, _):
        assert path.read_bytes() == b"working"
    assert len(calls) == 2
    replacement = publish(cache, b"next")
    assert not list(cache.root.rglob("working"))
    assert cache.results.used == len(b"next")
    with cache.results.acquire_working(replacement, formal=False) as (path, _, _):
        assert path.read_bytes() == b"working"
    assert len(calls) == 3


def test_working_cache_checks_source_identity_and_reference_chain(cache, monkeypatch):
    cache.results.settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    calls = 0

    def convert(source, destination):
        nonlocal calls
        calls += 1
        destination.write_bytes(source.read_bytes())

    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", convert)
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
    source_file = SourceFile(source_path, read_source_fingerprint(source_path))
    kind, refs = cache.results.publish_references(1, "1", "output", {"image": source_file}, {"image": ResultInfo()}, node_type="Test")
    assert kind == "output"
    wrapper_kind, wrapper_refs = cache.results.publish_references(
        1, "2", "output", {"image": refs[0]}, {"image": ResultInfo()}, node_type="Test"
    )
    assert wrapper_kind == "output"
    with cache.results.acquire_working(refs[0], formal=False) as (path, _, _):
        assert path.read_bytes() == b"original"
    with cache.results.acquire_working(wrapper_refs[0], formal=False) as (path, _, _):
        assert path.read_bytes() == b"original"
    assert calls == 1
    source_path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        with cache.results.acquire_working(wrapper_refs[0], formal=False):
            pytest.fail()
    assert not list(cache.root.rglob("working"))
    assert cache.results.used == 0


def test_working_cache_uses_leaf_kind_for_preview_reference(cache, monkeypatch):
    cache.results.settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    calls = []

    def convert(source, destination):
        calls.append(source)
        destination.write_bytes(b"working")

    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", convert)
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
    kind, refs = cache.results.publish_references(1, "2", "preview", {"image": output}, {"image": ResultInfo()}, node_type="Test")
    assert kind == "preview"
    preview = refs[0]
    with cache.results.acquire_with_info(preview, formal=False) as (_, outer_kind, _):
        assert outer_kind == "preview"
    with cache.results.acquire_working(preview, formal=False) as (first, _, _):
        assert first.read_bytes() == b"working"
    expected = cache.root / "M31" / "Stretch #1" / "working" / str(output.generation) / "image.fits"
    assert expected.is_file()
    with cache.results.acquire_working(preview, formal=False) as (second, _, _):
        assert second == expected
    assert len(calls) == 1


def test_working_lease_survives_replacement_and_migration_cleans(cache, monkeypatch):
    cache.results.settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", lambda source, destination: destination.write_bytes(b"working"))
    ref = publish(cache, b"first")
    with cache.results.acquire_working(ref, formal=False) as (working, _, _):
        replacement = publish(cache, b"second")
        assert working.read_bytes() == b"working"
        assert cache.results.used == len(b"first") + len(b"second") + len(b"working")
    assert not working.exists()
    assert cache.results.used == len(b"second")
    with cache.results.acquire_working(replacement, formal=False):
        pass
    assert cache.sync(snapshot("M42", "Moved", "M31")).canvas_id == 1
    moved = cache.root / "M42" / "Moved #1" / "working" / str(replacement.generation) / "image.fits"
    assert moved.is_file()
    assert cache.results.used == len(b"second") + len(b"working")
    with ThreadPoolExecutor(max_workers=1) as worker:
        with cache.results.acquire_working(replacement, formal=False):
            closed = worker.submit(cache.discard, "M42")
            with cache.results.lock:
                assert cache.results.lock.wait_for(lambda: (1, "1") not in cache.results.nodes, timeout=2)
            assert not closed.done()
        closed.result(timeout=2)
    assert cache.results.used == 0
    assert not (cache.root / "M42").exists()


def test_working_budget_evicts_idle_entries_and_rejects_overflow(cache, monkeypatch):
    cache.results.settings = RuntimeCacheSettings(cache_limit_bytes=11, minimum_free_bytes=0)
    with cache.results.begin(1, "1", "output", "multi", 6, node_type="Test") as run:
        for port in ("a", "b"):
            run.work.allocate_output_file_path(port, port + ".fits").write_bytes(b"one")
    ref = run.ref("a")
    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", lambda source, destination: destination.write_bytes(b"12345"))
    with cache.results.acquire_working(ref, formal=False) as (path, _, _):
        assert path.read_bytes() == b"12345"
    assert not list(cache.root.rglob("temp"))
    assert cache.results.used == 11
    with cache.results.acquire_working(run.ref("b")) as (path, _, _):
        assert path.read_bytes() == b"12345"
    assert cache.results.used == 11
    assert len(list((cache.root / "M31" / "Stretch #1" / "working").rglob("*.fits"))) == 1
    monkeypatch.setattr("astrophoto.services.nodes.results.inspect_input", lambda path: (WorkingFrame(path, (1, 1), None), 6))
    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", lambda *args: pytest.fail("Over-budget conversion started"))
    with pytest.raises(OSError, match="Insufficient"):
        with cache.results.acquire_working(ref, formal=False):
            pytest.fail()
    assert cache.results.used == 6
    assert not list(cache.root.rglob("working"))
    assert not list(cache.root.rglob("temp"))


def test_working_computation_does_not_hold_cache_lock(cache, monkeypatch):
    cache.results.settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    ref = publish(cache, b"source")

    def convert(source, destination):
        def probe_lock():
            acquired = cache.results.lock.acquire(timeout=1)
            if acquired:
                cache.results.lock.release()
            return acquired

        with ThreadPoolExecutor(max_workers=1) as probe:
            acquired = probe.submit(probe_lock).result(timeout=2)
        assert acquired
        destination.write_bytes(b"working")

    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", convert)
    with cache.results.acquire_working(ref, formal=False) as (path, _, _):
        assert path.read_bytes() == b"working"


def test_concurrent_conversion_publishes_one_file(cache, monkeypatch):
    from threading import Barrier
    from types import SimpleNamespace

    cache.results.settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    ref = publish(cache, b"source")
    barrier = Barrier(2)

    disk = SimpleNamespace(free=10)
    monkeypatch.setattr("astrophoto.services.nodes.results.disk_usage", lambda path: disk)

    def convert(source, destination):
        barrier.wait(timeout=5)
        destination.write_bytes(b"ready")
        disk.free = 0
        barrier.wait(timeout=5)

    def acquire():
        with cache.results.acquire_working(ref) as frame:
            return frame.path

    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", convert)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(acquire) for _ in range(2)]
        first, second = (future.result(timeout=10) for future in futures)
    assert first == second and first.read_bytes() == b"ready"
    assert cache.results.used == 11 and cache.results._reserved == 0
    assert not list(cache.root.rglob("temp"))


def test_cancel_conversion_releases_space_and_staging(cache, monkeypatch):
    ref = publish(cache)

    def cancel():
        raise InterruptedError("cancelled")

    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", lambda src, dest: dest.write_bytes(b"part"))
    with pytest.raises(InterruptedError, match="cancelled"), cache.results.acquire_working(ref, interrupt=cancel):
        pytest.fail()
    assert cache.results.used == 3 and cache.results._reserved == 0
    assert not list(cache.root.rglob("working"))
    assert not list(cache.root.rglob("temp"))


def test_concurrent_staging_survives_early_cleanup(cache, monkeypatch):
    from threading import Event

    cache.results.settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    ref = publish(cache, b"source")
    paused, resume = Event(), Event()

    def convert(source, destination):
        if not paused.is_set():
            paused.set()
            assert resume.wait(timeout=5)
        destination.write_bytes(b"ready")

    def read():
        with cache.results.acquire_working(ref) as frame:
            return frame.path.read_bytes()

    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", convert)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(read)
        assert paused.wait(timeout=5)
        try:
            assert read() == b"ready"
        finally:
            resume.set()
        assert first.result(timeout=5) == b"ready"
    assert not list(cache.root.rglob("temp"))


def test_stage_cleanup_failure_releases_reader(cache, monkeypatch):
    from astrophoto.storage.nodes.results import NodeWorkingFileStore

    ref = publish(cache)
    clean = NodeWorkingFileStore.remove_working_stage

    def fail(node_working_store, path):
        clean(node_working_store, path)
        raise PermissionError("busy stage")

    monkeypatch.setattr(NodeWorkingFileStore, "remove_working_stage", fail)
    monkeypatch.setattr("astrophoto.services.nodes.results.convert_fits", lambda src, dest: dest.write_bytes(b"ready"))
    with pytest.raises(PermissionError, match="busy stage"), cache.results.acquire_working(ref):
        pytest.fail()
    publish(cache, b"next")
    assert cache.results.used == 4 and cache.results._reserved == 0
    assert not list(cache.root.rglob("working"))
