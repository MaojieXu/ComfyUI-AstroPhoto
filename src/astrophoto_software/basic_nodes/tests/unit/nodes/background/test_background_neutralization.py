"""Check RGB sky neutralization against hand-calculated channel medians."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import NodeContext, RectSelector
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.background import background_neutralization as neutralization


def _context(tmp_path, pixels, region, *, bayer=False):
    source = tmp_path / "input.fits"
    header = fits.Header({"ROWORDER": "TOP-DOWN", "EXPTIME": 30})
    if bayer:
        header["BAYERPAT"] = "RGGB"
    fits.writeto(source, pixels, header, overwrite=True)
    return NodeContext(
        {neutralization.IMAGE: source, neutralization.SKY_REGION: region},
        {neutralization.RESULT: (tmp_path / "output.fits",)},
        BasicNodesEnvironment(),
        1,
        lambda: None,
    )


def test_background_neutralization_moves_channel_medians_to_the_middle_value(tmp_path):
    pixels = np.empty((3, 5, 6), dtype=np.float32)
    pixels[0] = -2.0
    pixels[1] = 3.0
    pixels[2] = 0.1
    pixels[0, 0, 0] = np.nan
    pixels[0, 1:3, 1:4] = [[0.1, 0.2, 0.3], [0.4, 0.5, np.nan]]
    pixels[1, 1:3, 1:4] = [[0.2, 0.4, 0.6], [0.8, np.nan, 1.2]]
    pixels[2, 1:3, 1:4] = [[1.0, 1.5, np.nan], [2.5, 3.0, 3.5]]
    ctx = _context(tmp_path, pixels, (1, 1, 3, 2))
    neutralization.execute(ctx)

    result, header = fits.getdata(ctx.output_path(neutralization.RESULT), header=True)
    offsets = np.asarray([0.3, 0.0, -1.9], dtype=np.float32)
    expected = pixels + offsets[:, None, None]
    np.testing.assert_allclose(result, expected, atol=1e-5, equal_nan=True)
    reference = result[:, 1:3, 1:4]
    np.testing.assert_allclose([np.nanmedian(plane) for plane in reference], [0.6, 0.6, 0.6], atol=1e-5)
    assert np.nanmin(result) < 0 and np.nanmax(result) > 1 and np.isnan(result[0, 0, 0])
    assert header["BITPIX"] == -32 and header["EXPTIME"] == 30


def test_background_neutralization_requires_sky_region_and_debayered_rgb(tmp_path):
    pixels = np.ones((3, 4, 5), dtype=np.float32)
    with pytest.raises(ValueError, match="sky region"):
        neutralization.execute(_context(tmp_path, pixels, None))
    with pytest.raises(ValueError, match="RGB image"):
        neutralization.process(np.ones((5, 6), dtype=np.float32), (1, 1, 2, 2))
    with pytest.raises(ValueError, match="Debayer"):
        neutralization.execute(_context(tmp_path, pixels, (1, 1, 2, 2), bayer=True))


def test_background_neutralization_node_declaration():
    assert neutralization.NODE.node_id == "AstroPhotoBackgroundNeutralizationV2"
    assert neutralization.NODE.category.en == "Background"
    assert neutralization.NODE.category.zh == "背景"
    assert [parameter.id for parameter in neutralization.NODE.parameters] == ["sky_region"]
    assert [port.id for port in neutralization.NODE.outputs] == ["result"]
    assert any(isinstance(component, RectSelector) for component in neutralization.NODE.components)
    preview = next(component for component in neutralization.NODE.components if hasattr(component, "default"))
    assert preview.default is neutralization.IMAGE
    assert set(preview.sources) == {neutralization.IMAGE, neutralization.RESULT}
    assert neutralization.NODE.execution is not None and neutralization.NODE.execution.require_same_size
