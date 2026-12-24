"""Check full-size working FITS, execution and publication."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.nodes import NodeContext, register
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.results import AuthorizedSourceFile, NodeResultStore
from astrophoto.storage.media.reading import read_source_fingerprint
from astrophoto_software.basic_nodes.bundle import BasicNodesBundle
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.detail import gaussian_denoise
from astrophoto_software.basic_nodes.nodes.pixel_math import merge_rgb, pixel_math, split_rgb
from astrophoto_software.basic_nodes.nodes.stretch import auto_stretch, linear_stretch


@pytest.mark.parametrize("node", [pixel_math.NODE, linear_stretch.NODE, auto_stretch.NODE], ids=lambda node: node.node_id)
def test_float32_output_does_not_depend_on_viewer_range(tmp_path, node):
    image = np.array([[-0.2, 0.3, 1.4], [0.0, 0.8, np.nan]], dtype="f4")
    source, output = tmp_path / "input.fits", tmp_path / "result.fits"
    fits.writeto(source, image)
    port = node.inputs[0]
    ctx = NodeContext(
        values={port: source, **{p: p.default for p in node.parameters}},
        paths={node.outputs[0]: (output,)},
        env=BasicNodesEnvironment(),
        checkpoint=lambda: None,
        input_ranges={port: (-100, 999)},
    )
    node.backend(ctx)
    result, header = fits.getdata(output, header=True)
    assert header["BITPIX"] == -32 and "BZERO" not in header and "BSCALE" not in header
    if node is auto_stretch.NODE:
        assert np.isnan(result[1, 2])
        assert np.nanmin(result) == 0 and np.nanmax(result) == pytest.approx(1)
    else:
        np.testing.assert_array_equal(result, image)
    np.testing.assert_array_equal(fits.getdata(source), image)


def test_split_merge_preserves_pixels_and_grid(tmp_path):
    rgb = np.linspace(-0.5, 2.0, 60, dtype="f4").reshape(3, 4, 5)
    rgb[1, 0, 0] = np.nan
    source = tmp_path / "rgb.fits"
    fits.writeto(source, rgb, fits.Header({"CRPIX1": 2.5, "CTYPE3": "RGB"}))
    planes = [tmp_path / f"{port.id}.fits" for port in split_rgb.OUTPUTS]
    env = BasicNodesEnvironment()
    split_rgb.execute(
        NodeContext(
            {split_rgb.IMAGE: source},
            {port: (path,) for port, path in zip(split_rgb.OUTPUTS, planes, strict=True)},
            env,
            lambda: None,
        )
    )
    for path in planes:
        assert "CTYPE3" not in fits.getheader(path)
    output = tmp_path / "roundtrip.fits"
    merge_rgb.execute(
        NodeContext(
            dict(zip(merge_rgb.NODE.inputs, planes, strict=True)),
            {merge_rgb.RESULT: (output,)},
            env,
            lambda: None,
        )
    )
    image, header = fits.getdata(output, header=True)
    np.testing.assert_array_equal(image, rgb)
    assert header["CRPIX1"] == 2.5 and header["CTYPE3"] == "RGB" and header["BITPIX"] == -32


def test_full_grid_gaussian_trials_and_formal_read_the_same_source(tmp_path, monkeypatch):
    entry = next(item for item in register(BasicNodesBundle) if item.node is gaussian_denoise.NODE and not item.batch)
    pixels = np.zeros((7, 9), dtype=np.float32)
    pixels[2, 3] = 1
    path = tmp_path / "source.fits"
    fits.writeto(path, pixels, fits.Header({"ROWORDER": "TOP-DOWN"}))
    identity = read_source_fingerprint(path)
    results = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    for node, kind in (("1", "source"), ("2", entry.node.node_id), ("3", entry.node.node_id)):
        root = tmp_path / node
        root.mkdir()
        results.attach_node_cache(1, node, root, kind)
    _, refs = results.publish_node_references(
        1, "1", "output", {"image": AuthorizedSourceFile(path, identity)}, {}, registered_node_type="source"
    )
    seen = []
    load = BasicNodesEnvironment.load

    def record(self, source):
        seen.append(source)
        return load(self, source)

    monkeypatch.setattr(BasicNodesEnvironment, "load", record)
    expected = gaussian_denoise.process(pixels, 2.0)
    for node, trial in (("2", True), ("2", False), ("3", True)):
        output = run_node_operation(entry, results, 1, node, {"image": refs[0], "sigma": 2.0}, trial)
        with results.acquire_result_path(output.execution_result_references[0], is_formal_lease=not trial) as file:
            data, header = fits.getdata(file, header=True)
            assert header["BITPIX"] == -32 and header["ROWORDER"] == "TOP-DOWN"
            np.testing.assert_array_equal(data, expected)
    assert seen == [path, path, path]
    assert not list(tmp_path.rglob("working"))
    np.testing.assert_array_equal(fits.getdata(path), pixels)
    assert read_source_fingerprint(path) == identity
