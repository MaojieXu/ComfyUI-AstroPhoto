"""Check independent RGB gain multiplication and node defaults."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import NodeContext
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.color_calibration import rgb_gain


def _context(tmp_path, pixels, *, bayer=False):
    source = tmp_path / "input.fits"
    header = fits.Header({"ROWORDER": "TOP-DOWN", "EXPTIME": 45})
    if bayer:
        header["BAYERPAT"] = "RGGB"
    fits.writeto(source, pixels, header, overwrite=True)
    return NodeContext(
        {
            rgb_gain.IMAGE: source,
            rgb_gain.RED_GAIN: 0.5,
            rgb_gain.GREEN_GAIN: 2.0,
            rgb_gain.BLUE_GAIN: 3.0,
        },
        {rgb_gain.RESULT: (tmp_path / "output.fits",)},
        BasicNodesEnvironment(),
        1,
        lambda: None,
    )


def test_rgb_gain_multiplies_each_plane_without_clipping(tmp_path):
    pixels = np.array(
        [
            [[-2.0, 3.0], [0.25, np.nan]],
            [[1.5, -4.0], [0.5, 2.0]],
            [[10.0, 0.1], [-3.0, 4.0]],
        ],
        dtype=np.float32,
    )
    ctx = _context(tmp_path, pixels)
    rgb_gain.execute(ctx)

    result, header = fits.getdata(ctx.output_path(rgb_gain.RESULT), header=True)
    expected = pixels * np.asarray([0.5, 2.0, 3.0], dtype=np.float32)[:, None, None]
    np.testing.assert_allclose(result, expected, atol=1e-6, equal_nan=True)
    assert result[0, 0, 0] < 0 and result[2, 0, 0] > 1 and np.isnan(result[0, 1, 1])
    assert header["BITPIX"] == -32 and header["EXPTIME"] == 45


def test_rgb_gain_defaults_are_unity_and_reject_non_rgb_or_bayer(tmp_path):
    assert [field.default for field in (rgb_gain.RED_GAIN, rgb_gain.GREEN_GAIN, rgb_gain.BLUE_GAIN)] == [1.0, 1.0, 1.0]
    pixels = np.ones((3, 4, 4), dtype=np.float32)
    np.testing.assert_array_equal(rgb_gain.process(pixels), pixels)
    with pytest.raises(ValueError, match="RGB image"):
        rgb_gain.process(np.ones((4, 4), dtype=np.float32))
    with pytest.raises(ValueError, match="Debayer"):
        rgb_gain.execute(_context(tmp_path, pixels, bayer=True))


def test_rgb_gain_node_declaration():
    assert rgb_gain.NODE.node_id == "AstroPhotoRGBGain"
    assert rgb_gain.NODE.category.en == "Color Calibration"
    assert rgb_gain.NODE.category.zh == "色彩校正"
    assert [parameter.id for parameter in rgb_gain.NODE.parameters] == ["red_gain", "green_gain", "blue_gain"]
    assert [port.id for port in rgb_gain.NODE.outputs] == ["result"]
    assert rgb_gain.NODE.execution is not None and not rgb_gain.NODE.execution.require_same_size
