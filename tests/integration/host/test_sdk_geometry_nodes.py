"""Exercise SDK geometry nodes through the host's FITS execution path."""

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from astrophoto.core.config.cache import CacheSettings
from tests.support.node_sdk.examples import examples, image, new_header, read, write
from tests.support.node_sdk.geometry import geometry_examples
from astrophoto.node_sdk import NodeContext, NodeDefinition, Registration, Text, register
from astrophoto.services.nodes.cache import CacheNode, CanvasCache, CanvasSnapshot
from astrophoto.services.nodes.execution import execute_node
from astrophoto.services.nodes.results import NodeResult, NodeResults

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
def results(tmp_path: Path) -> Iterator[NodeResults]:
    cache = CanvasCache(tmp_path, CacheSettings(minimum_free_bytes=0, preview_compute_factor=2))
    definitions = (_source.node, _crop.node, _points.node, _rgb_source)
    cache.start(frozenset(node.node_id for node in definitions))
    try:
        cache.sync(
            CanvasSnapshot(
                canvas="SDK Geometry",
                nodes=[CacheNode(id=str(i), name=node.title.en, type=node.node_id) for i, node in enumerate(definitions, 1)],
            )
        )
        yield cache.results
    finally:
        cache.close()


def test_formal_rgb_geometry(results: NodeResults) -> None:
    source = execute_node(Registration(_rgb_source, examples), results, 1, "4", {}, False).output(image)
    crop = execute_node(_crop, results, 1, "2", {"image": source, "area": "[2,1,3,2]"}, False).output(_result)
    assert isinstance(crop, NodeResult)
    with results.acquire(crop) as path:
        pixels, header = read(path)
    np.testing.assert_array_equal(pixels, _rgb[..., 1:3, 2:5][..., ::-1, :])
    assert header["ROWORDER"] == "BOTTOM-UP"
    assert (header["CRPIX1"], header["CRPIX2"]) == (4.5, 1.5)
    assert results.info(crop).placement == (2, 1, 3, 2)
    assert results.info(crop).original_size == (3, 2)

    points = execute_node(_points, results, 1, "3", {"image": source, "sample_points": "[[2,1],[4,3]]"}, False).output(_result)
    assert isinstance(points, NodeResult)
    with results.acquire(points) as path:
        pixels, header = read(path)
    expected_mean = (_rgb[:, 1, 2] + _rgb[:, 3, 4]) / 2
    np.testing.assert_array_equal(pixels, _rgb[..., ::-1, :] - expected_mean[:, None, None])
    assert header["ROWORDER"] == "BOTTOM-UP"
    assert (header["CRPIX1"], header["CRPIX2"]) == (6.5, 4.5)

    for parameters in ({}, {"sample_points": "[]"}):
        unchanged = execute_node(_points, results, 1, "3", {"image": source, **parameters}, False).output(_result)
        assert isinstance(unchanged, NodeResult)
        with results.acquire(unchanged) as path:
            np.testing.assert_array_equal(read(path)[0], _rgb[..., ::-1, :])


def test_trial_maps_original_selection_to_synthetic_fits(results: NodeResults) -> None:
    source = execute_node(_source, results, 1, "1", {}, True).output(image)
    reduced = (np.arange(1024, dtype=np.float32).reshape(32, 32) + 2)[::2, ::2]

    crop = execute_node(_crop, results, 1, "2", {"image": source, "area": "[3,5,4,4]"}, True).output(_result)
    assert isinstance(crop, NodeResult)
    with results.acquire(crop, formal=False) as path:
        pixels, header = read(path)
        np.testing.assert_array_equal(pixels, reduced[2:5, 1:4])
        assert header["ROWORDER"] == "TOP-DOWN"
    assert results.info(crop).placement == (3, 5, 4, 4)
    assert results.info(crop).original_size == (4, 4)

    points = execute_node(_points, results, 1, "3", {"image": source, "sample_points": "[[1,1],[7,5]]"}, True).output(_result)
    assert isinstance(points, NodeResult)
    with results.acquire(points, formal=False) as path:
        np.testing.assert_array_equal(read(path)[0], reduced - (reduced[0, 0] + reduced[2, 3]) / 2)
