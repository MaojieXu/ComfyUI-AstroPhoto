"""Test registered preview graphs over real FITS, with independent expected pixels."""

import asyncio
from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
from threading import Event
from uuid import uuid4

import numpy as np
from astropy.io import fits
from PIL import Image
import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.core.errors import StorageError
from astrophoto.nodes.registry import NODE_DEFINITIONS
from astrophoto.workflow.execution.executor import execute_node
from astrophoto.workflow.preview.compute import preview_rect
from astrophoto.workflow.preview.service import Link, Node, PreviewService
from astrophoto_software.test.bundle import PreviewBundle, TestBundle as Bundle
from astrophoto_software.test.nodes import multiply, add


@pytest.fixture
def graph(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    tab = str(uuid4())
    storage.node_results.sync_page("page", 1, {tab: list("123456789")})
    svc = PreviewService(storage, (*NODE_DEFINITIONS, *Bundle.registrations, *PreviewBundle.registrations))
    try:
        yield svc, tab
    finally:
        storage.close()


def frame(folder, name, value, shape=(8, 8)):
    path = folder / f"{name}.fit"
    fits.writeto(path, np.full(shape, value, dtype="float32"))
    return Node("AstroPhotoFileSource", {"source": str(path)})


def branch(source, a=2, b=3):
    return {"1": source,
            "2": Node("TestMultiplyPixels", {"image": Link("1", "file_path"), "factor": a}),
            "3": Node("TestMultiplyPixels", {"image": Link("1", "file_path"), "factor": b}),
            "4": Node("TestAdd", {"left": Link("2", "result"), "right": Link("3", "result")})}


def pixels(svc, image):
    version = svc.cache.current[image.slot]
    assert version.id == image.version
    return fits.getdata(version.paths[image.slot[2]])


def test_demand_and_only_changed_branch_recomputes(graph, tmp_path, monkeypatch):
    svc, tab = graph
    source = frame(tmp_path, "x", 10)
    calls = []
    original, combine = multiply.multiply_pixels, add.add

    def scale(env, src, factor, dest):
        calls.append(factor)
        original(env, src, factor, dest)

    def plus(env, left, right, dest):
        calls.append("add")
        combine(env, left, right, dest)

    monkeypatch.setattr(multiply, "multiply_pixels", scale)
    monkeypatch.setattr(add, "add", plus)
    for a, b, expected, operations in [(2, 3, 50, [2, 3, "add"]), (4, 3, 70, [4, "add"]), (4, 1, 50, [1, "add"])]:
        calls.clear()
        svc.update(tab, branch(source, a, b))
        assert svc.inspect(tab, "4", "result") == 1 and not calls
        for mode in ("normal", "normal", "none", "strong"):
            result = asyncio.run(svc.request(tab, "4", "result", mode=mode))
            np.testing.assert_array_equal(pixels(svc, result), np.full((4, 4), expected))
            assert calls == operations
        svc.cache.limit = 0
        svc.cache.trim()
        assert svc.cache.used == 0
        assert asyncio.run(svc.request(tab, "4", "result")).version == result.version
        assert calls == operations
    np.testing.assert_array_equal(fits.getdata(tmp_path / "x.fit"), np.full((8, 8), 10))


def test_winner_restore_and_input_cannot_promote(graph, tmp_path):
    svc, tab = graph
    source = frame(tmp_path, "x", 0.1)

    def candidate(factor):
        svc.update(tab, branch(source, factor))
        return asyncio.run(svc.request(tab, "2", "result", mode="none"))

    first = candidate(2)
    svc.set_best(first)
    old = svc.cache.best[first.slot]
    assert old is svc.cache.current[first.slot]
    winner = candidate(3)
    svc.set_best(winner)
    assert not old.directory.exists()
    last = candidate(4)
    loser = svc.cache.current[last.slot]
    before, after = asyncio.run(svc.compare(last))
    assert before == winner.png and after == last.png and before != after
    with pytest.raises(StorageError):
        svc.finish(last)
    restored = candidate(svc.restore_best(last)["factor"])
    assert svc.finish(restored)["factor"] == 3
    assert not loser.directory.exists()
    input_view = asyncio.run(svc.request(tab, "2", "image", direction="input"))
    with pytest.raises(StorageError, match="input"):
        svc.set_best(input_view)
    svc.update(tab, branch(frame(tmp_path, "other", 5)))
    with pytest.raises(StorageError):
        svc.set_best(restored)
    assert restored.slot not in svc.cache.best


def test_all_planes_share_selected_frame_version(graph, tmp_path):
    check_frame_version(graph, tmp_path, count=3, selected=2)


def check_frame_version(graph, tmp_path, *, count, selected):
    """Select by one-based frame number, then share its ID across every port."""
    svc, tab = graph
    for i in range(1, count + 1):
        frame(tmp_path, f"Light_{i:04}", i)
    svc.update(tab, {"1": Node("AstroPhotoFolderSource", {"source": str(tmp_path)}),
                     "2": Node("TestSplitPlanesBatch", {"image": Link("1", "folder_path")})})
    red = asyncio.run(svc.request(tab, "2", "red", index=selected - 1))
    assert red.count == count and red.filename == f"Light_{selected:04}.fit"
    for port in ("red", "green_1", "green_2", "blue"):
        result = asyncio.run(svc.request(tab, "2", port, frame_id=red.frame_id))
        assert result.version == red.version
        np.testing.assert_array_equal(pixels(svc, result), np.full((2, 2), selected))
    with pytest.raises(StorageError):
        asyncio.run(svc.request(tab, "2", "red", frame_id="absent"))


def formal(svc, node_id, name, **inputs):
    return execute_node(svc.registry[name], inputs, svc.storage, node_id=node_id, metadata={"workflow": {"id": "demo"}},
                        checkpoint=lambda: None).values[0]


def test_selection_changes_preview_and_execution_together(graph, tmp_path):
    check_selection(graph, tmp_path, count=3, groups=[(3, 4), (2, 3)], single_number=3)


def check_selection(graph, tmp_path, *, count, groups, single_number):
    """Compare preview and execution for shrinking prefixes and a single selected frame."""
    svc, tab = graph
    folder = tmp_path / "frames"
    folder.mkdir()
    for i in range(1, count + 1):
        frame(folder, f"Light_{i:04}", i)
    names = sorted(p.name for p in folder.iterdir())
    filename = f"Light_{single_number:04}.fit"
    selections = [(names[:size], mean) for size, mean in groups]
    for selected, expected in [*selections, ([filename], single_number * 2)]:
        selection = json.dumps(selected)
        svc.update(tab, {"1": Node("AstroPhotoFolderSource", {"source": str(folder)}),
                         "2": Node("AstroPhotoExtractFiles", {"folder_path": Link("1", "folder_path"), "selection": selection}),
                         "3": Node("TestMultiplyPixelsBatch", {"image": Link("2", "folder_path"), "factor": 2}),
                         "4": Node("TestAverage", {"frames": Link("3", "result")})})
        result = asyncio.run(svc.request(tab, "4", "result"))
        np.testing.assert_array_equal(pixels(svc, result), np.full((4, 4), expected))
        subset = formal(svc, "2", "AstroPhotoExtractFiles", folder_path=str(folder), selection=selection)
        doubled = formal(svc, "3", "TestMultiplyPixelsBatch", image=subset, factor=2)
        for path in (subset, doubled):
            assert sorted(p.name for p in Path(path).iterdir()) == selected
        average = formal(svc, "4", "TestAverage", frames=doubled)
        np.testing.assert_array_equal(fits.getdata(average), np.full((8, 8), expected))
    single = formal(svc, "5", "AstroPhotoExtractFile", folder_path=str(folder), selection=filename)
    assert Path(single) == folder / filename
    np.testing.assert_array_equal(fits.getdata(formal(svc, "6", "TestMultiplyPixels", image=single, factor=2)), single_number * 2)


@pytest.mark.parametrize("cancel_all", [True, False])
def test_shared_request_waits_for_last_worker(graph, tmp_path, monkeypatch, cancel_all):
    svc, tab = graph
    svc.update(tab, branch(frame(tmp_path, "image", 1)))
    started, release = Event(), Event()
    calls = []
    original = multiply.multiply_pixels

    def blocked(*args):
        calls.append(1)
        started.set()
        assert release.wait(10)
        original(*args)

    monkeypatch.setattr(multiply, "multiply_pixels", blocked)

    async def exercise():
        first, second = [asyncio.create_task(svc.request(tab, "2", "result")) for _ in range(2)]
        try:
            assert await asyncio.to_thread(started.wait, 5)
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            if cancel_all:
                second.cancel()
                await asyncio.sleep(0)
                assert not second.done()
        finally:
            release.set()
        if cancel_all:
            with pytest.raises(asyncio.CancelledError):
                await second
        else:
            np.testing.assert_array_equal(pixels(svc, await second), 2)
        assert calls == [1] and not svc.pending and not svc.demands

    asyncio.run(exercise())


def test_rgb_orientation_and_no_disk_space(graph, tmp_path):
    svc, tab = graph
    sources = {str(i): frame(tmp_path, i, i) for i in range(1, 4)}
    with fits.open(tmp_path / "2.fit", mode="update") as hdus:
        hdus[0].header["ROWORDER"] = "TOP-DOWN"
        hdus[0].data[0] = 9
    inputs = {name: Link(str(i), "file_path") for i, name in enumerate(("red", "green", "blue"), 1)}
    svc.update(tab, {**sources, "4": Node("TestMergeRGB", inputs)}, binning=1)
    reserves = []
    reserve = svc.cache.node_write

    def record(size):
        reserves.append(size)
        return reserve(size)

    svc.cache.node_write = record
    rgb = asyncio.run(svc.request(tab, "4", "result"))
    data = pixels(svc, rgb)
    assert data.shape == (3, 8, 8)
    assert list(data[:, 0, 0]) == [1, 2, 3] and data[1, -1, 0] == 9
    assert Image.open(BytesIO(rgb.png)).size == (8, 8)
    assert max(reserves) >= 5760 + data.nbytes
    for port in inputs:
        _, result, before, count = asyncio.run(svc.browse(tab, "4", "result", "output", None, "normal", True, port))
        assert result and before and count == 1
        expected = asyncio.run(svc.request(tab, "4", port, direction="input", mode="normal", linked=True))
        assert before.png == expected.png
        assert before.frame_id == expected.frame_id
        assert before.curve.channels != result.curve.channels
    svc.set_best(rgb)

    def no_space(size):
        raise StorageError("INSUFFICIENT_DISK_SPACE")

    svc.cache.node_write = no_space
    with pytest.raises(StorageError, match="INSUFFICIENT_DISK_SPACE"):
        with svc.cache.writing(100):
            pytest.fail("no writer should start")
    assert svc.cache.best[rgb.slot].valid("result")


@pytest.mark.parametrize("shape, area, expected", [
    ((8, 8), [1, 1, 4, 4], (3, 3)), ((8, 8), [2, 2, 4, 4], (2, 2)),
    ((8, 8), [7, 7, 1, 1], (1, 1)), ((24, 32), [7, 5, 24, 16], (9, 13)),
])
def test_preview_rounds_outward_and_execution_keeps_original_rect(graph, tmp_path, shape, area, expected):
    check_crop(graph, tmp_path, shape, area, expected)


def check_crop(graph, tmp_path, shape, area, expected):
    """Compare outward rounding in the preview with exact full-resolution crop dimensions."""
    svc, tab = graph
    source = frame(tmp_path, "x", 1, shape)
    svc.update(tab, {"1": source, "2": Node("TestCrop", {"image": Link("1", "file_path"), "area": area})})
    image = asyncio.run(svc.request(tab, "2", "result"))
    assert pixels(svc, image).shape == expected
    full = formal(svc, "2", "TestCrop", image=source.inputs["source"], area=area)
    assert fits.getdata(full).shape == (area[3], area[2])


@pytest.mark.parametrize("kind, params", [
    ("TestCrop", {"area": [2, 1, 3, 4]}),
    ("TestSubtractRegionMean", {"background_reference": [2, 1, 3, 4]}),
    ("TestSubtractPointMean", {"sample_points": [[2, 1], [4, 3]]}),
    ("TestThreshold", {"mode": "binary", "level": 32, "inclusive": True}),
])
def test_gradient_selection_and_threshold(graph, tmp_path, kind, params):
    svc, tab = graph
    data = np.arange(64, dtype="float32").reshape(8, 8)
    path = tmp_path / "gradient.fit"
    fits.writeto(path, data, header=fits.Header({"ROWORDER": "TOP-DOWN"}))
    source = Node("AstroPhotoFileSource", {"source": str(path)})
    svc.update(tab, {"1": source, "2": Node(kind, {"image": Link("1", "file_path"), **params})}, binning=1)
    image = asyncio.run(svc.request(tab, "2", "result", mode="none"))
    crop = data[1:5, 2:5]
    expected = {"TestCrop": crop, "TestSubtractRegionMean": data - crop.mean(),
                "TestSubtractPointMean": data - (data[1, 2] + data[3, 4]) / 2, "TestThreshold": data >= 32}
    np.testing.assert_array_equal(pixels(svc, image), expected[kind])
    if kind == "TestThreshold":
        assert set(np.asarray(Image.open(BytesIO(image.png))).flatten()) == {0, 255}


@pytest.mark.parametrize("shape", [(8, 9), (9, 8)])
def test_batch_crop_checks_all_dimensions_even_with_skip(graph, tmp_path, shape):
    svc, tab = graph
    folder = tmp_path / "frames"
    folder.mkdir()
    frame(folder, "a", 1)
    frame(folder, "b", 2, shape)
    for kind, params in [("TestMultiplyPixelsBatch", {"factor": 2}), ("TestCropBatch", {"area": [0, 0, 2, 2]})]:
        svc.update(tab, {"1": Node("AstroPhotoFolderSource", {"source": str(folder)}),
                         "2": Node(kind, {"image": Link("1", "folder_path"), "on_error": "skip", **params}),
                         "3": Node("TestAverage", {"frames": Link("2", "result")})})
        if kind == "TestMultiplyPixelsBatch":
            result = formal(svc, "2", kind, image=str(folder), **params)
            assert fits.getdata(Path(result) / "b.fit").shape == shape
        else:
            with pytest.raises(StorageError) as preview:
                asyncio.run(svc.request(tab, "3", "result"))
            with pytest.raises(StorageError) as full:
                formal(svc, "2", kind, image=str(folder), on_error="skip", **params)
            assert preview.value.code == full.value.code
            assert "8" in str(preview.value) and "9" in str(full.value)


def test_partial_average_bad_frame_never_substituted(graph, tmp_path):
    svc, tab = graph
    folder = tmp_path / "images"
    folder.mkdir()
    for i in range(1, 4):
        frame(folder, i, i)
    (folder / "4.fit").write_bytes(b"broken")
    for policy in ("stop", "skip"):
        svc.update(tab, {"1": Node("AstroPhotoFolderSource", {"source": str(folder)}),
                         "2": Node("TestMultiplyPixelsBatch", {"image": Link("1", "folder_path"), "on_error": policy}),
                         "3": Node("TestAverage", {"frames": Link("2", "result")})})
        if policy == "stop":
            with pytest.raises(StorageError):
                asyncio.run(svc.request(tab, "3", "result"))
        else:
            image = asyncio.run(svc.request(tab, "3", "result"))
            assert (image.state, image.succeeded, image.total) == ("partial", 3, 4)
            assert image.failures[0].filename == "4.fit"
            meta, images = asyncio.run(svc.observe(svc.graphs[tab], tab, "3", "result", "output", False))
            assert len(images) == 1 and meta["failed"] == 1
            assert meta["state"] == "partial" and meta["failures"][0]["filename"] == "4.fit"
            np.testing.assert_array_equal(pixels(svc, image), 4)
            with pytest.raises(StorageError):
                asyncio.run(svc.request(tab, "2", "result", index=3))
    for path in folder.glob("*.fit"):
        path.write_bytes(b"invalid")
    with pytest.raises(StorageError):
        asyncio.run(svc.request(tab, "3", "result"))


def test_stale_worker_cannot_publish_or_remove_new_best(graph, tmp_path, monkeypatch):
    svc, tab = graph
    source = frame(tmp_path, "x", 10)
    svc.update(tab, branch(source))
    started, release = Event(), Event()
    original = multiply.multiply_pixels

    def delayed(env, src, factor, dest):
        if factor == 2:
            started.set()
            assert release.wait(10)
        original(env, src, factor, dest)

    monkeypatch.setattr(multiply, "multiply_pixels", delayed)

    async def exercise():
        old = asyncio.create_task(svc.request(tab, "2", "result"))
        try:
            assert await asyncio.to_thread(started.wait, 5)
            svc.update(tab, branch(source, 4))
            winner = await svc.request(tab, "2", "result")
            svc.set_best(winner)
        finally:
            release.set()
        with pytest.raises(StorageError) as cancelled:
            await old
        assert cancelled.value.code in {"OPERATION_CANCELLED", "SOURCE_CHANGED"}
        assert svc.cache.best[winner.slot].id == winner.version
        np.testing.assert_array_equal(pixels(svc, winner), 40)

    asyncio.run(exercise())


def test_cross_tab_eviction_respects_recent_reads_and_best(graph, tmp_path):
    svc, first = graph
    second = str(uuid4())
    svc.store.sync_page("page", 2, {first: list("1234"), second: list("1234")})
    for tab in (first, second):
        svc.update(tab, branch(frame(tmp_path, tab, 1)))
    a, b, again = [asyncio.run(svc.request(tab, "2", "result")) for tab in (first, second, first)]
    assert a.version == again.version
    cache = svc.cache
    version_a, version_b = cache.current[a.slot], cache.current[b.slot]
    svc.set_best(again)
    cache.limit = 0
    cache.trim()
    assert cache.used == 0
    cache.limit = 2
    cache.put((version_a, "a"), "A", 1)
    cache.put((version_b, "b"), "B", 1)
    assert cache.get((version_a, "a")) == "A"
    cache.put((version_a, "other"), "C", 1)
    assert cache.get((version_b, "b")) is None and cache.used == 2

    @contextmanager
    def enough_after_eviction(size):
        if version_b.directory.exists():
            raise StorageError("CACHE_LIMIT_EXCEEDED")
        yield

    cache.node_write = enough_after_eviction
    with cache.writing(1):
        assert version_a.valid("result") and not version_b.directory.exists()
    svc.store.sync_page("page", 3, {second: list("1234")})
    assert not version_a.directory.exists() and not cache.best
    assert asyncio.run(svc.request(second, "2", "result")).png


def test_multiport_pointer_failure_keeps_all_old_ports(graph, tmp_path, monkeypatch):
    from dataclasses import replace
    svc, tab = graph
    svc.update(tab, {"1": frame(tmp_path, "a", 2), "2": Node("TestSplitPlanes", {"image": Link("1", "file_path")})})
    red = asyncio.run(svc.request(tab, "2", "red"))
    version = svc.cache.current[red.slot]
    refs = list(version.root.rglob("ref.json"))
    assert len(refs) == 1
    before = refs[0].read_bytes()

    def fail(*args):
        raise OSError("interrupted pointer write")

    monkeypatch.setattr(svc.cache, "write_json", fail)
    with pytest.raises(OSError, match="interrupted"):
        svc.cache.point("current", red.slot, replace(version, id=uuid4().hex))
    assert refs[0].read_bytes() == before
    assert len(version.paths) == 4 and all(svc.cache.current[version.slot(k)] is version for k in version.paths)


def test_aggregate_mixed_branches_are_order_independent(graph, tmp_path):
    svc, tab = graph
    nodes = {"1": frame(tmp_path, "one", 1), "2": frame(tmp_path, "nine", 9),
             "3": Node("TestMultiplyPixels", {"image": Link("1", "file_path"), "factor": 2}),
             "5": Node("TestAverage", {"frames": Link("4", "folder_path")})}
    edges = Link("2", "file_path"), Link("3", "result")
    for order in (edges, edges[::-1]):
        nodes["4"] = Node("AstroPhotoAggregate", {"files": order, "folders": ()})
        svc.update(tab, nodes)
        image = asyncio.run(svc.request(tab, "5", "result"))
        np.testing.assert_array_equal(pixels(svc, image), 5.5)


def test_skip_then_stop_preserves_previous_batch(graph, tmp_path):
    check_skip_then_stop(graph, tmp_path, count=3, broken={"001.fit"})


def check_skip_then_stop(graph, tmp_path, *, count, broken):
    """Retain the previous successful output when strict execution fails."""
    svc, _ = graph
    folder = tmp_path / "batch"
    folder.mkdir()
    for i in range(count):
        frame(folder, f"{i:03}", i)
    for name in broken:
        (folder / name).write_bytes(b"bad")
    output = Path(formal(svc, "3", "TestMultiplyPixelsBatch", image=str(folder), on_error="skip"))
    expected = {p.name for p in folder.iterdir()} - broken
    assert len(expected) == count - len(broken) and {p.name for p in output.iterdir()} == expected
    assert {item["filename"] for item in json.loads((output.parent / "failures.json").read_text())["failures"]} == broken
    with pytest.raises(StorageError):
        formal(svc, "3", "TestMultiplyPixelsBatch", image=str(folder))
    assert {p.name for p in output.iterdir()} == expected


def test_cross_stretch_readers_share_compute_after_first_cancel(graph, tmp_path, monkeypatch):
    svc, tab = graph
    svc.update(tab, branch(frame(tmp_path, "image", 1)))
    started, release = Event(), Event()
    calls = []
    original = multiply.multiply_pixels

    def blocked(*args):
        calls.append(1)
        started.set()
        assert release.wait(10)
        original(*args)

    monkeypatch.setattr(multiply, "multiply_pixels", blocked)

    async def exercise():
        first = asyncio.create_task(svc.request(tab, "2", "result", mode="normal"))
        try:
            assert await asyncio.to_thread(started.wait, 5)
            second = asyncio.create_task(svc.request(tab, "2", "result", mode="strong"))
            async with asyncio.timeout(5):
                while True:
                    with svc.store.lock:
                        if len(svc.pending) == 2 and all(len(group) == 2 for group in svc.demands.values()):
                            break
                    await asyncio.sleep(0.001)
            first.cancel()
            await asyncio.sleep(0)
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await first
        image = await second
        np.testing.assert_array_equal(pixels(svc, image), 2)
        assert calls == [1] and not svc.pending and not svc.demands
        assert all(version.readers == 0 for version in svc.cache.versions)

    asyncio.run(exercise())


@pytest.mark.parametrize("crop_first", [True, False])
def test_uniform_dimensions_follow_producer_before_or_after_selection(graph, tmp_path, crop_first):
    svc, tab = graph
    folder = tmp_path / "frames"
    folder.mkdir()
    frame(folder, "a", 1)
    other = folder / "b.fit"
    frame(folder, "b", 2)
    steps = [("TestCropBatch", "image", "result", {"area": [0, 0, 2, 2]}),
             ("AstroPhotoExtractFiles", "folder_path", "folder_path", {"selection": '["a.fit"]'})]
    if not crop_first:
        steps.reverse()
    nodes = {"1": Node("AstroPhotoFolderSource", {"source": str(folder)})}
    edge = Link("1", "folder_path")
    for i, (kind, arg, port, params) in enumerate(steps, 2):
        nodes[str(i)] = Node(kind, {arg: edge, **params})
        edge = Link(str(i), port)
    nodes["4"] = Node("TestAverage", {"frames": edge})
    svc.update(tab, nodes)
    warmed = asyncio.run(svc.request(tab, "4", "result"))
    np.testing.assert_array_equal(pixels(svc, warmed), 1)
    fits.writeto(other, np.ones((8, 9), dtype="float32"), overwrite=True)
    crop = "2" if crop_first else "3"
    assert asyncio.run(svc.request(tab, crop, "result", index=0)).png
    if crop_first:
        with pytest.raises(StorageError, match="b.fit.*9x8.*8x8") as preview:
            asyncio.run(svc.request(tab, "4", "result"))
        with pytest.raises(StorageError, match="b.fit.*9x8.*8x8") as full:
            formal(svc, "2", "TestCropBatch", image=str(folder), area=[0, 0, 2, 2])
        assert preview.value.code == full.value.code
    else:
        selected = formal(svc, "2", "AstroPhotoExtractFiles", folder_path=str(folder), selection='["a.fit"]')
        result = formal(svc, "3", "TestCropBatch", image=selected, area=[0, 0, 2, 2])
        np.testing.assert_array_equal(fits.getdata(Path(result) / "a.fit"), np.ones((2, 2)))
        assert asyncio.run(svc.request(tab, "4", "result")).version == warmed.version


def test_skipped_collision_preserves_selected_file_through_aggregation(graph, tmp_path):
    svc, tab = graph
    dirs = [tmp_path / name for name in "abc"]
    for folder in dirs:
        folder.mkdir()
    frame(dirs[0], "good", 1)
    (dirs[0] / "x.fit").write_bytes(b"broken")
    frame(dirs[1], "x", 2)
    frame(dirs[2], "x", 3)
    nodes = {str(i): Node("AstroPhotoFolderSource", {"source": str(d)}) for i, d in enumerate(dirs, 1)}
    nodes["4"] = Node("TestMultiplyPixelsBatch", {"image": Link("1", "folder_path"), "on_error": "skip"})
    nodes["5"] = Node("AstroPhotoAggregate", {"folders": (Link("4", "result"), Link("2", "folder_path"),
                                                        Link("3", "folder_path"))})
    nodes["6"] = Node("AstroPhotoExtractFile", {"folder_path": Link("5", "folder_path"), "selection": "x_2.fit"})
    svc.update(tab, nodes)
    image = asyncio.run(svc.request(tab, "6", "file_path"))
    svc.set_best(image)
    np.testing.assert_array_equal(pixels(svc, image), 2)
    batch = formal(svc, "4", "TestMultiplyPixelsBatch", image=str(dirs[0]), on_error="skip")
    out = formal(svc, "5", "AstroPhotoAggregate", folders={"folder0": batch, "folder1": str(dirs[1]), "folder2": str(dirs[2])})
    chosen = formal(svc, "6", "AstroPhotoExtractFile", folder_path=out, selection="x_2.fit")
    np.testing.assert_array_equal(fits.getdata(chosen), 2)
    np.testing.assert_array_equal(fits.getdata(Path(out) / "x_3.fit"), 3)
    assert not (Path(out) / "x.fit").exists()


def test_skip_before_strict_batch_checks_only_delivered_frames(graph, tmp_path):
    svc, tab = graph
    folder = tmp_path / "frames"
    folder.mkdir()
    frame(folder, "a", 1)
    (folder / "b.fit").write_bytes(b"bad")
    svc.update(tab, {"1": Node("TestMultiplyPixelsBatch", {"image": str(folder), "on_error": "skip"}),
                     "2": Node("TestCropBatch", {"image": Link("1", "result"), "area": [0, 0, 2, 2]}),
                     "3": Node("TestAverage", {"frames": Link("2", "result")})})
    image = asyncio.run(svc.request(tab, "3", "result"))
    assert image.succeeded == 1 and [f.filename for f in image.failures] == ["b.fit"]
    np.testing.assert_array_equal(pixels(svc, image), 2)
    batch = formal(svc, "1", "TestMultiplyPixelsBatch", image=str(folder), on_error="skip")
    cropped = formal(svc, "2", "TestCropBatch", image=batch, area=[0, 0, 2, 2])
    np.testing.assert_array_equal(fits.getdata(formal(svc, "3", "TestAverage", frames=cropped)), 2)
    frame(folder, "c", 3, (8, 9))
    with pytest.raises(StorageError, match="9x8"):
        asyncio.run(svc.request(tab, "3", "result"))


@pytest.mark.parametrize("kind", ["TestAdd", "TestAverage"])
def test_original_grid_conflict_hidden_by_rounding(graph, tmp_path, kind):
    svc, tab = graph
    folder = tmp_path / "frames"
    folder.mkdir()
    frame(folder, "a", 1)
    frame(folder, "b", 2, (8, 9))
    args = {"frames": str(folder)} if kind == "TestAverage" else {
        "left": str(folder / "a.fit"), "right": str(folder / "b.fit")}
    svc.update(tab, {"1": Node(kind, args)})
    with pytest.raises(StorageError, match="9x8"):
        asyncio.run(svc.request(tab, "1", "result"))
    with pytest.raises(StorageError, match=r"\(8, 9\)"):
        formal(svc, "1", kind, **args)


@pytest.mark.parametrize("mode", ["none", "normal", "strong"])
@pytest.mark.parametrize("linked", [False, True])
def test_observe_shares_curve_and_rejects_old_choice(graph, tmp_path, mode, linked, monkeypatch):
    from astrophoto.workflow.preview import service

    svc, tab = graph
    path = tmp_path / "gradient.fit"
    fits.writeto(path, np.linspace(.01, .3, 192, dtype="float32").reshape(3, 8, 8))
    source = Node("AstroPhotoFileSource", {"source": str(path)})
    original = service.render_pixels
    curves = []

    def track(*args, **options):
        result = original(*args, **options)
        curves.append((options.get("curve"), result[1]))
        return result

    monkeypatch.setattr(service, "render_pixels", track)

    def view(factor, compare):
        snapshot = svc.update(tab, branch(source, factor))
        return asyncio.run(svc.observe(snapshot, tab, "2", "result", "output", compare,
                                       mode=mode, linked=linked, region=[1, 1, 2, 2]))

    assert view(2, True)[0]["state"] == "baseline_required"
    base, _ = view(2, False)
    assert view(3, False)[0]["best"] == base["best"]
    current, images = view(3, True)
    assert curves[-1][0] is curves[0][1]
    assert [Image.open(BytesIO(data)).size for data in images] == [(2, 2), (2, 2)]
    with pytest.raises(StorageError) as stale:
        asyncio.run(svc.decide(svc.graphs[tab], tab, "2", "result", current["frame_id"], "old",
                               current["current"], "accept_current", []))
    assert stale.value.code == "PREVIEW_STALE"
    assert view(4, True)[0]["best"] == base["best"]


def test_equal_size_shifted_crop_cannot_be_compared(graph, tmp_path):
    svc, tab = graph
    source = frame(tmp_path, "source", .2)

    def crop(x):
        return svc.update(tab, {"1": source, "2": Node("TestCrop", {"image": Link("1", "file_path"),
                                                                  "area": [x, 0, 4, 4]})})

    asyncio.run(svc.observe(crop(0), tab, "2", "result", "output", False))
    with pytest.raises(StorageError, match="Incompatible geometry"):
        asyncio.run(svc.observe(crop(2), tab, "2", "result", "output", True))


def test_agent_frame_identity_and_independent_output_baselines(graph, tmp_path):
    check_frame_identity(graph, tmp_path, count=3, selected=2)


def check_frame_identity(graph, tmp_path, *, count, selected):
    """Track a selected frame across insertion, output ports and deletion."""
    svc, tab = graph
    folder = tmp_path / "frames"
    folder.mkdir()
    for index in range(1, count + 1):
        frame(folder, f"Light_{index:04}", index)
    snapshot = svc.update(tab, {"1": Node("AstroPhotoFolderSource", {"source": str(folder)}),
                                "2": Node("TestSplitPlanesBatch", {"image": Link("1", "folder_path")})})

    def read(node, port, **options):
        return asyncio.run(svc.observe(snapshot, tab, node, port, "output", False, **options))[0]

    for index in (0, selected - 1, count - 1):
        source = read("1", "folder_path", index=index)
        assert not source["comparable"] and source["filename"] == f"Light_{index+1:04}.fit"
    for options in ({}, {"index": count}, {"frame_id": "missing"}):
        with pytest.raises(StorageError):
            read("2", "red", **options)
    red = read("2", "red", index=selected - 1)
    assert red["count"] == count and red["filename"] == f"Light_{selected:04}.fit"
    assert len(svc.cache.best) == 1
    frame_id = red["frame_id"]
    frame(folder, "A", .5)
    blue = read("2", "blue", frame_id=frame_id)
    assert blue["index"] == selected and blue["current"] == red["current"]
    assert len(svc.cache.best) == 2
    (folder / red["filename"]).unlink()
    with pytest.raises(StorageError):
        read("2", "blue", frame_id=frame_id)


def test_comparison_cancellation_waits_for_render_and_releases_readers(graph, tmp_path, monkeypatch):
    svc, tab = graph
    source = frame(tmp_path, "a", .1)
    first = svc.update(tab, branch(source))
    asyncio.run(svc.observe(first, tab, "2", "result", "output", False))
    svc.update(tab, branch(source, 4))
    candidate = asyncio.run(svc.request(tab, "2", "result"))
    best = svc.cache.best[candidate.slot]
    current = svc.cache.current[candidate.slot]
    entered, release = Event(), Event()
    render = svc._render

    def blocked(*args):
        entered.set()
        assert release.wait(5)
        return render(*args)

    monkeypatch.setattr(svc, "_render", blocked)

    async def exercise():
        task = asyncio.create_task(svc.compare(candidate))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            task.cancel()
            await asyncio.sleep(0)
            assert not task.done() and best.readers and current.readers
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert best.readers == current.readers == 0

    asyncio.run(exercise())


@pytest.mark.parametrize("error,code", [(FileNotFoundError, "SOURCE_NOT_FOUND"), (PermissionError, "SOURCE_UNREADABLE")])
def test_count_failure_preserves_other_ports(graph, tmp_path, monkeypatch, error, code):
    svc, tab = graph
    folder = tmp_path / "folder"
    folder.mkdir()
    snapshot = svc.update(tab, {"1": Node("AstroPhotoFolderSource", {"source": str(folder)})})
    original = Path.iterdir

    def fail(path):
        if path == folder:
            raise error(2, "injected directory failure")
        return original(path)

    monkeypatch.setattr(Path, "iterdir", fail)
    ports = [dict(port="folder_path", direction="output"), dict(port="absent", direction="input")]
    rows = asyncio.run(svc.count_ports(snapshot, tab, "1", ports))
    assert rows == [{**ports[0], "count_error": code}, {**ports[1], "count_error": "PREVIEW_UNAVAILABLE"}]
    assert not svc.cache.current


CROP_AREAS = (None, [3, 1, 20, 12], [31, 23, 1, 1])
CROP_FACTORS = (1, 2, 4)


@pytest.mark.parametrize("area", CROP_AREAS)
@pytest.mark.parametrize("factor", CROP_FACTORS)
def test_crop_grid_rounds_outward(area, factor):
    x, y, w, h = area or (0, 0, 32, 24)
    left, top = x // factor, y // factor
    right, bottom = int(np.ceil((x + w) / factor)), int(np.ceil((y + h) / factor))
    rect = preview_rect(area, (32, 24), (32 // factor, 24 // factor), "crop")
    assert rect == (left, top, right - left, bottom - top)


@pytest.mark.parametrize("batch", [False, True])
@pytest.mark.parametrize("area,factor", list(zip(CROP_AREAS, CROP_FACTORS, strict=True)))
def test_crop_pair_preserves_input_grid(graph, tmp_path, batch, area, factor):
    check_crop_pair(graph, tmp_path, batch, area, factor)


def check_crop_pair(graph, tmp_path, batch, area, factor):
    """Verify the placement and rendered pixels on the actual single or batch graph."""
    svc, tab = graph
    folder = tmp_path / "inputs"
    folder.mkdir()
    raw = np.arange(24 * 32, dtype="f4").reshape(24, 32)
    fits.writeto(folder / "one.fit", raw, fits.Header({"ROWORDER": "TOP-DOWN"}))
    name = "TestCropBatch" if batch else "TestCrop"
    selector = svc.registry[name].describe()["components"][-1]
    assert selector == dict(type="RectSelector", view="viewer", bind="area", crop_output="result")
    assert "crop_output" not in svc.registry["TestSubtractRegionMean"].describe()["components"][-1]
    source = Node("AstroPhotoFolderSource", {"source": str(folder)}) if batch else Node(
        "AstroPhotoFileSource", {"source": str(folder / "one.fit")})
    link = Link("1", "folder_path" if batch else "file_path")
    svc.update(tab, {"1": source, "2": Node(name, {"image": link, "area": area})}, binning=factor)
    _, image, before, _ = asyncio.run(svc.browse(tab, "2", "result", "output", None, "none", True, "image"))
    x, y, w, h = area or (0, 0, 32, 24)
    left, top = x // factor, y // factor
    right, bottom = int(np.ceil((x+w)/factor)), int(np.ceil((y+h)/factor))
    assert image.placement == (left, top, right-left, bottom-top)
    assert image.original == (w, h) and before.original == (32, 24)
    assert before.dimensions == (32//factor, 24//factor)
    expected = np.asarray(Image.fromarray(raw).resize(before.dimensions, Image.Resampling.BILINEAR))
    np.testing.assert_allclose(pixels(svc, image), expected[top:bottom, left:right])
