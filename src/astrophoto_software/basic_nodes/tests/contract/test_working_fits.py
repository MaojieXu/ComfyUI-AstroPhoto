"""Verify real FITS I/O independently of the host and result service."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import NodeContext
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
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
        compute_factor=1,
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
            1,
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
            1,
            lambda: None,
        )
    )
    image, header = fits.getdata(output, header=True)
    np.testing.assert_array_equal(image, rgb)
    assert header["CRPIX1"] == 2.5 and header["CTYPE3"] == "RGB" and header["BITPIX"] == -32
