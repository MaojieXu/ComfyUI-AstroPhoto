"""Exercise SDK geometry nodes through the host's FITS execution path."""

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from tests.support.nodes.examples import examples, image, new_header, read, write
from tests.support.nodes.geometry import geometry_examples

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.nodes import NodeContext, NodeDefinition, Registration, Text, register
from astrophoto.services.nodes.cache import CanvasCacheNodeRecord, CanvasCacheSnapshotRecord, CanvasResultCache
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.results import NodeResultStore, PublishedNodeReference

_label = Text("RGB fixture", "RGB 测试图")
_rgb = np.arange(3 * 6 * 8, dtype=np.float32).reshape(3, 6, 8)


def _generate_rgb(ctx: NodeContext) -> None:
    header = new_header()
    header["ROWORDER"] = "BOTTOM-UP"
    header["CRPIX1"] = 6.5
    header["CRPIX2"] = 4.5
    write(ctx.output_path(image), _rgb[..., ::-1, :], header)


_rgb_source = NodeDefinition("AstroPhotoSdkGeometryRgbFixture", _label, (image,), _generate_rgb)
_source, *_ = register(examples)
_crop, _points = register(geometry_examples)
_result = _crop.outputs[0]


@pytest.fixture
def results(tmp_path: Path) -> Iterator[NodeResultStore]:
    cache = CanvasResultCache(tmp_path, RuntimeCacheSettings(minimum_free_bytes=0))
    definitions = (_source.node, _crop.node, _points.node, _rgb_source)
    cache.start_canvas_cache(frozenset(node.node_id for node in definitions))
    try:
        cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(
                canvas="SDK Geometry",
                nodes=[CanvasCacheNodeRecord(id=str(i), name=node.title.en, type=node.node_id) for i, node in enumerate(definitions, 1)],
            )
        )
        yield cache.node_result_store
    finally:
        cache.close_canvas_cache()


def test_formal_rgb_geometry(results: NodeResultStore) -> None:
    source = run_node_operation(Registration(_rgb_source, examples), results, 1, "4", {}, False).resolve_output_port(image)
    crop = run_node_operation(_crop, results, 1, "2", {"image": source, "area": "[2,1,3,2]"}, False).resolve_output_port(_result)
    assert isinstance(crop, PublishedNodeReference)
    with results.acquire_result_path(crop) as path:
        pixels, header = read(path)
    np.testing.assert_array_equal(pixels, _rgb[..., 1:3, 2:5][..., ::-1, :])
    assert header["ROWORDER"] == "BOTTOM-UP"
    assert (header["CRPIX1"], header["CRPIX2"]) == (4.5, 1.5)
    assert results.read_result_metadata(crop).output_placement_rect == (2, 1, 3, 2)
    assert results.read_result_metadata(crop).original_pixel_dimensions == (3, 2)

    points = run_node_operation(_points, results, 1, "3", {"image": source, "sample_points": "[[2,1],[4,3]]"}, False).resolve_output_port(
        _result
    )
    assert isinstance(points, PublishedNodeReference)
    with results.acquire_result_path(points) as path:
        pixels, header = read(path)
    expected_mean = (_rgb[:, 1, 2] + _rgb[:, 3, 4]) / 2
    np.testing.assert_array_equal(pixels, _rgb[..., ::-1, :] - expected_mean[:, None, None])
    assert header["ROWORDER"] == "BOTTOM-UP"
    assert (header["CRPIX1"], header["CRPIX2"]) == (6.5, 4.5)

    for parameters in ({}, {"sample_points": "[]"}):
        unchanged = run_node_operation(_points, results, 1, "3", {"image": source, **parameters}, False).resolve_output_port(_result)
        assert isinstance(unchanged, PublishedNodeReference)
        with results.acquire_result_path(unchanged) as path:
            np.testing.assert_array_equal(read(path)[0], _rgb[..., ::-1, :])


def test_trial_uses_actual_selection_in_synthetic_fits(results: NodeResultStore) -> None:
    source = run_node_operation(_source, results, 1, "1", {}, True).resolve_output_port(image)
    source_pixels = np.arange(1024, dtype=np.float32).reshape(32, 32) + 2

    crop = run_node_operation(_crop, results, 1, "2", {"image": source, "area": "[3,5,4,4]"}, True).resolve_output_port(_result)
    assert isinstance(crop, PublishedNodeReference)
    with results.acquire_result_path(crop, is_formal_lease=False) as path:
        pixels, header = read(path)
        np.testing.assert_array_equal(pixels, source_pixels[5:9, 3:7])
        assert header["ROWORDER"] == "TOP-DOWN"
    assert results.read_result_metadata(crop).output_placement_rect == (3, 5, 4, 4)
    assert results.read_result_metadata(crop).original_pixel_dimensions == (4, 4)

    points = run_node_operation(_points, results, 1, "3", {"image": source, "sample_points": "[[1,1],[7,5]]"}, True).resolve_output_port(
        _result
    )
    assert isinstance(points, PublishedNodeReference)
    with results.acquire_result_path(points, is_formal_lease=False) as path:
        np.testing.assert_array_equal(read(path)[0], source_pixels - (source_pixels[1, 1] + source_pixels[5, 7]) / 2)
