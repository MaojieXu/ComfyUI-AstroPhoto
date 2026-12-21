"""Exercise frame demand, FITS geometry, and published metadata through execution."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from numpy.typing import NDArray

from astrophoto.core.config.cache import CacheSettings
from astrophoto.host.nodes.views import receipt
from astrophoto.node_sdk.context import RegionReport
from astrophoto.node_sdk import (
    Batch,
    Geometry,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    RectSelector,
    Region,
    RegionsSelector,
    SoftwareBundle,
    Text,
    register,
)
from astrophoto.services.nodes.execution import execute_node
from astrophoto.services.nodes.preview.frames import image_size
from astrophoto.services.nodes.results import NodeResults, ResultInfo, SourceFile
from astrophoto.storage.media.reading import source_fingerprint

label = Text("Image", "图像")
frames = Output.sequence("frames", label=label, members=3, display_range=(0.0, 10.0))
image = Input.image("image", label=label)
result = Output.image("result", label=label)
rect = Parameter.rect("rect", label=label, relative_to=image)
points = Parameter.points("points", label=label, relative_to=image)
read: Callable[[Path], NDArray[np.float32]] = fits.getdata
write: Callable[..., None] = fits.writeto


def generate(ctx: NodeContext) -> None:
    header = fits.Header({"APORIGW": 9, "APORIGH": 7})
    for index in range(frames.members):
        pixels = np.full((7, 9), index, dtype=np.float32)
        write(ctx.output_path(frames, index), pixels[:: ctx.compute_factor, :: ctx.compute_factor], header=header)


@pytest.fixture
def sample(tmp_path: Path):
    calls: list[int] = []
    selections = []

    def copy_frame(ctx: NodeContext) -> None:
        pixels = read(ctx[image])
        calls.append(int(pixels[0, 0]))
        write(ctx.output_path(result), pixels)

    def crop_frame(ctx: NodeContext) -> None:
        pixels = read(ctx[image])
        area = ctx[rect]
        selections.append((area, ctx[points], ctx.geometry[image]))
        if area is not None:
            left, top, width, height = area
            pixels = pixels[top : top + height, left : left + width]
        write(ctx.output_path(result), pixels)

    source = NodeDefinition("Source", label, (frames,), generate)
    batch = NodeDefinition("Copy", label, (result,), copy_frame, inputs=(image,), execution=Batch(image))
    view = Preview(image, result)
    crop = NodeDefinition(
        "Crop",
        label,
        (result,),
        crop_frame,
        inputs=(image,),
        parameters=(rect, points),
        components=(view, RectSelector(view, rect, result)),
    )
    source_entry, _, batch_entry, crop_entry = register(SoftwareBundle("test", label, label, (source, batch, crop)))
    results = NodeResults(CacheSettings(minimum_free_bytes=0))
    for node, entry in (("1", source_entry), ("2", batch_entry), ("3", batch_entry), ("4", crop_entry)):
        path = tmp_path / node
        path.mkdir()
        results.attach(1, node, path, entry.node.node_id)
    return results, source_entry, batch_entry, crop_entry, calls, selections


@pytest.mark.parametrize("preview,factor", [(False, 1), (True, 1), (True, 2)])
@pytest.mark.parametrize("dtype,value,expected", [(np.uint16, 32768, 32768 / 65535), (np.uint8, 128, 128 / 255)])
def test_unsigned_working_samples(sample, tmp_path, preview, factor, dtype, value, expected):
    results, source, _, crop, _, _ = sample
    path = tmp_path / "unsigned.fits"
    write(path, np.full((8, 8), value, dtype=dtype))
    before = path.read_bytes()
    _, refs = results.publish_references(
        1, "1", "output", {"image": SourceFile(path, source_fingerprint(path))}, {}, node_type=source.node.node_id
    )
    seen = []

    def copy_frame(ctx: NodeContext) -> None:
        assert ctx.input_ranges[image] == (0.0, 1.0)
        assert ctx.geometry[image] == Geometry((8, 8), (8 // factor, 8 // factor))
        pixels = read(ctx[image])
        assert pixels.dtype.kind == "f" and pixels.dtype.itemsize == 4
        np.testing.assert_allclose(pixels, expected, rtol=1e-6)
        seen.append(ctx[image])
        write(ctx.output_path(result), pixels)

    entry = replace(crop, node=replace(crop.node, backend=copy_frame))
    upstream = refs[0]
    for node in ("4", "5", "6"):
        if node != "4":
            root = tmp_path / node
            root.mkdir()
            results.attach(1, node, root, entry.node.node_id)
        supplied = {"image": upstream if node == "6" else refs[0]}
        publication = execute_node(entry, results, 1, node, supplied, preview, preview_compute_factor=factor)
        if node == "4":
            upstream = publication.refs[0]
    assert seen[0] == seen[1] != seen[2]
    assert path.read_bytes() == before


def test_integer_node_output_is_rejected(sample):
    results, source, _, _, _, _ = sample

    def invalid(ctx: NodeContext) -> None:
        for index in range(frames.members):
            write(ctx.output_path(frames, index), np.ones((4, 4), dtype=np.uint16))

    entry = replace(source, node=replace(source.node, backend=invalid))
    with pytest.raises(ValueError, match="float32"):
        execute_node(entry, results, 1, "1", {}, False)


def test_batch_cancel_stops_before_reducing_next_frame(sample, monkeypatch):
    from astrophoto.services.nodes import results as result_service

    results, source, batch, _, _, _ = sample
    generated = execute_node(source, results, 1, "1", {}, False)
    reduced = []
    reduce_fits = result_service.reduce_fits

    def reduce(path, target, factor):
        reduce_fits(path, target, factor)
        reduced.append(path)

    def interrupt():
        if reduced:
            raise InterruptedError("Cancelled")

    monkeypatch.setattr(result_service, "reduce_fits", reduce)
    with pytest.raises(InterruptedError, match="Cancelled"):
        execute_node(batch, results, 1, "2", {"image": generated.refs}, True, interrupt=interrupt)
    assert len(reduced) == 1


def test_trial_batch_preserves_sparse_suffix_through_two_nodes(sample):
    results, source, batch, _, calls, _ = sample
    generated = execute_node(source, results, 1, "1", {"astrophoto_frame": 2}, True)
    assert tuple(ref.port for ref in generated.refs) == ("frames.0", "frames.1", "frames.2")
    assert results.info(generated.refs[2]).original_size == (9, 7)

    first = execute_node(batch, results, 1, "2", {"image": generated.refs, "astrophoto_frame": 2}, True)
    second = execute_node(batch, results, 1, "3", {"image": first.refs, "astrophoto_frame": 2}, True)
    assert calls == [2, 2]
    assert tuple(ref.port for ref in first.refs) == tuple(ref.port for ref in second.refs) == ("result.2",)
    ref = second.refs[0]
    assert results.describe(1, "3", ref.generation, "result.2") == (ref, "preview")
    assert results.info(ref) == ResultInfo((9, 7), (0.0, 10.0), frame_count=3)
    with pytest.raises(KeyError):
        results.describe(1, "3", ref.generation, "result.0")
    with pytest.raises(ValueError, match="unavailable"):
        execute_node(batch, results, 1, "3", {"image": first.refs, "astrophoto_frame": 0}, True)

    all_frames = execute_node(batch, results, 1, "2", {"image": generated.refs, "astrophoto_frame": -1}, True)
    assert calls == [2, 2, 0, 1, 2]
    assert tuple(r.port for r in all_frames.refs) == ("result.0", "result.1", "result.2")
    with pytest.raises(RuntimeError, match="Stale"):
        results.describe(1, "2", first.refs[0].generation, "result.2")


def test_selected_trial_reuses_complete_formal_batch_chain(sample):
    results, source, batch, _, calls, _ = sample
    generated = execute_node(source, results, 1, "1", {}, False)
    full_first = execute_node(batch, results, 1, "2", {"image": generated.refs}, False)
    full_second = execute_node(batch, results, 1, "3", {"image": full_first.refs}, False)
    trial_source = execute_node(source, results, 1, "1", {"astrophoto_frame": 2}, True, preview_compute_factor=1)
    trial_first = execute_node(batch, results, 1, "2", {"image": trial_source.refs, "astrophoto_frame": 2}, True, preview_compute_factor=1)
    trial_second = execute_node(batch, results, 1, "3", {"image": trial_first.refs, "astrophoto_frame": 2}, True, preview_compute_factor=1)
    assert trial_first == full_first
    assert trial_second == full_second
    assert calls == [0, 1, 2, 0, 1, 2]


def test_odd_fits_geometry_and_crop_metadata(sample):
    results, source, _, crop, _, selections = sample
    generated = execute_node(source, results, 1, "1", {}, False)
    supplied = {"image": generated.refs[0], "rect": "[3,2,4,3]", "points": "[[0,0],[8,6]]"}
    trial = execute_node(crop, results, 1, "4", supplied, True)
    assert selections == [((1, 1, 3, 2), ((0, 0), (3, 3)), Geometry((9, 7), (4, 4)))]
    assert results.info(trial.refs[0]) == ResultInfo((4, 3), (0.0, 10.0), (3, 2, 4, 3), 1)
    with results.acquire(trial.refs[0], formal=False) as path:
        assert image_size(path) == (3, 2)

    with pytest.raises(ValueError, match="outside"):
        execute_node(crop, results, 1, "4", {**supplied, "rect": "[8,0,2,1]"}, True)
    with pytest.raises(ValueError, match="outside"):
        execute_node(crop, results, 1, "4", {**supplied, "points": "[[9,6]]"}, True)
    assert execute_node(crop, results, 1, "4", supplied, True) == trial
    formal = execute_node(crop, results, 1, "4", supplied, False)
    assert selections[-1] == ((3, 2, 4, 3), ((0, 0), (8, 6)), Geometry((9, 7), (9, 7)))
    assert results.info(formal.refs[0]) == results.info(trial.refs[0])


def test_regions_map_original_selection_and_report_only_single_frame(sample, tmp_path):
    results, source, _, _, _, _ = sample
    generated = execute_node(source, results, 1, "1", {}, False)
    regions = Parameter.regions("regions", label=label, relative_to=image)
    seen = []

    reports = [
        RegionReport(index=0, total=6, valid=[5], levels=[1.0], dispersion=[0.2], residual_sigma=[1.4],
             accepted=[True], reason="accepted"),
        RegionReport(index=1, total=0, valid=[0], levels=[None], dispersion=[None], residual_sigma=[None],
             accepted=[False], reason="disabled"),
    ]

    def select_regions(ctx: NodeContext) -> None:
        pixels = read(ctx[image])
        seen.append((ctx[regions], dict(ctx.original_regions), ctx.geometry[image]))
        ctx.sampling_size = ctx.geometry[image].original_size
        if ctx[regions] is not None:
            ctx.region_report.extend(reports)
        write(ctx.output_path(result), pixels)

    view = Preview(image, result)
    node = NodeDefinition(
        "Regions",
        label,
        (result,),
        select_regions,
        inputs=(image,),
        parameters=(regions,),
        execution=Batch(image),
        components=(view, RegionsSelector(view, regions)),
    )
    single, batch = register(SoftwareBundle("region-test", label, label, (node,)))
    for node_id, entry in (("5", single), ("6", batch)):
        path = tmp_path / node_id
        path.mkdir()
        results.attach(1, node_id, path, entry.node.node_id)

    region_json = (
        '[{"x":2,"y":1,"width":3,"height":2,"override":{"sigma_high":1.8}},'
        '{"x":7,"y":6,"width":2,"height":1,"enabled":false}]'
    )
    supplied = {"image": generated.refs[0], "regions": region_json}
    original = (
        Region(2, 1, 3, 2, override={"sigma_high": 1.8}),
        Region(7, 6, 2, 1, enabled=False),
    )
    mapped = (
        Region(0, 0, 3, 2, override={"sigma_high": 1.8}),
        Region(3, 3, 1, 1, enabled=False),
    )
    expected_seen = (mapped, {regions: original}, Geometry((9, 7), (4, 4)))

    published = execute_node(single, results, 1, "5", supplied, True)
    assert seen == [expected_seen]
    published_info = results.info(published.refs[0])
    assert published_info.region_report == tuple(reports)
    assert published_info.sampling_size == (9, 7)
    data = receipt(single, results, published, supplied)
    assert data["region_report"] == reports
    assert data["sampling_size"] == (9, 7)

    cached = execute_node(single, results, 1, "5", supplied, True)
    assert cached == published
    cached_info = results.info(cached.refs[0])
    assert cached_info.region_report == published_info.region_report
    assert cached_info.sampling_size == published_info.sampling_size
    cached_data = receipt(single, results, cached, supplied)
    assert cached_data["region_report"] == data["region_report"]
    assert cached_data["sampling_size"] == data["sampling_size"]

    seen.clear()
    batch_supplied = {"image": generated.refs, "regions": region_json}
    all_frames = execute_node(batch, results, 1, "6", batch_supplied, True)
    assert len(all_frames.refs) == 3
    assert seen == [expected_seen] * 3
    for ref in all_frames.refs:
        info = results.info(ref)
        assert info.region_report == ()
        assert info.sampling_size is None
    batch_data = receipt(batch, results, all_frames, batch_supplied)
    assert "region_report" not in batch_data
    assert "sampling_size" not in batch_data

    with pytest.raises(ValueError, match="Rectangle outside the original image"):
        execute_node(single, results, 1, "5", {**supplied, "regions": '[{"x":8,"y":0,"width":2,"height":1}]'}, True)
