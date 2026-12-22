"""Check white balance against hand-calculated robust reference medians."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import NodeContext, RectSelector
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.color_calibration import white_balance


def _context(tmp_path, pixels, region, *, bayer=False):
    source = tmp_path / "input.fits"
    header = fits.Header({"ROWORDER": "TOP-DOWN", "EXPTIME": 75})
    if bayer:
        header["BAYERPAT"] = "RGGB"
    fits.writeto(source, pixels, header, overwrite=True)
    return NodeContext(
        {white_balance.IMAGE: source, white_balance.NEUTRAL_REFERENCE: region},
        {white_balance.RESULT: (tmp_path / "output.fits",)},
        BasicNodesEnvironment(),
        1,
        lambda: None,
    )


def test_white_balance_uses_all_finite_reference_pixels(tmp_path):
    pixels = np.empty((3, 4, 5), dtype=np.float32)
    pixels[0] = -0.5
    pixels[1] = 2.0
    pixels[2] = 1.5
    pixels[0, 1:3, 1:4] = [[-0.2, -0.1, 0.1], [0.2, 0.3, np.nan]]
    pixels[1, 1:3, 1:4] = [[-0.1, 0.0, 0.2], [0.3, 0.4, np.nan]]
    pixels[2, 1:3, 1:4] = [[-0.1, -0.05, 0.05], [0.1, 0.15, np.nan]]
    ctx = _context(tmp_path, pixels, (1, 1, 3, 2))
    white_balance.execute(ctx)

    result, header = fits.getdata(ctx.output_path(white_balance.RESULT), header=True)
    expected = pixels * np.asarray([2.0, 1.0, 4.0], dtype=np.float32)[:, None, None]
    np.testing.assert_allclose(result, expected, atol=1e-6, equal_nan=True)
    assert header["BITPIX"] == -32 and header["EXPTIME"] == 75
    reference = result[:, 1:3, 1:4]
    np.testing.assert_allclose([np.nanmedian(plane) for plane in reference], [0.2, 0.2, 0.2], atol=1e-6)


def test_white_balance_requires_positive_reference_and_debayered_input(tmp_path):
    pixels = np.ones((3, 4, 5), dtype=np.float32)
    with pytest.raises(ValueError, match="neutral reference"):
        white_balance.execute(_context(tmp_path, pixels, None))
    with pytest.raises(ValueError, match="Debayer"):
        white_balance.execute(_context(tmp_path, pixels, (1, 1, 2, 2), bayer=True))
    mixed = pixels.copy()
    mixed[0, 1:3, 1:4] = [[-3.0, -2.0, -1.0], [0.0, 0.1, 0.2]]
    with pytest.raises(ValueError, match="positive robust medians"):
        white_balance.process(mixed, (1, 1, 3, 2))
    zero = pixels.copy()
    zero[:, 1:3, 1:3] = 0.0
    with pytest.raises(ValueError, match="positive robust medians"):
        white_balance.process(zero, (1, 1, 2, 2))


def test_white_balance_node_declaration():
    assert white_balance.NODE.node_id == "AstroPhotoWhiteBalance"
    assert white_balance.NODE.category.en == "Color Calibration"
    assert white_balance.NODE.category.zh == "色彩校正"
    assert [parameter.id for parameter in white_balance.NODE.parameters] == ["neutral_reference"]
    assert [port.id for port in white_balance.NODE.outputs] == ["result"]
    assert any(isinstance(component, RectSelector) for component in white_balance.NODE.components)
    preview = next(component for component in white_balance.NODE.components if hasattr(component, "default"))
    assert preview.default is white_balance.IMAGE
    assert set(preview.sources) == {white_balance.IMAGE, white_balance.RESULT}
    assert white_balance.NODE.execution is not None and white_balance.NODE.execution.require_same_size
