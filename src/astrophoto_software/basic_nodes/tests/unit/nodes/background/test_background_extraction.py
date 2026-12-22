"""Check per-plane photutils background extraction and preview scaling."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import Geometry, NodeContext, Preview, Slider
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.background import background_extraction as extraction


def _context(tmp_path, pixels, box_size=8, original_size=None, bayer=False):
    source = tmp_path / "input.fits"
    header = fits.Header({"ROWORDER": "TOP-DOWN", "EXPTIME": 60})
    if bayer:
        header["BAYERPAT"] = "RGGB"
    fits.writeto(source, pixels, header, overwrite=True)
    height, width = pixels.shape[-2:]
    original_size = original_size or (width, height)
    return NodeContext(
        {extraction.IMAGE: source, extraction.BOX_SIZE: box_size},
        {
            extraction.RESULT: (tmp_path / "result.fits",),
            extraction.BACKGROUND: (tmp_path / "background.fits",),
        },
        BasicNodesEnvironment(),
        1,
        lambda: None,
        geometry={extraction.IMAGE: Geometry(original_size, (width, height))},
    )


def test_background_extraction_removes_each_plane_model_and_preserves_nan(tmp_path):
    backgrounds = np.asarray([-0.25, 0.75, 2.0], dtype=np.float32)
    pixels = np.broadcast_to(backgrounds[:, None, None], (3, 16, 16)).copy()
    pixels[:, 8, 8] += 5.0
    pixels[:, 0, 0] = np.nan
    ctx = _context(tmp_path, pixels)
    extraction.execute(ctx)

    result, result_header = fits.getdata(ctx.output_path(extraction.RESULT), header=True)
    model, model_header = fits.getdata(ctx.output_path(extraction.BACKGROUND), header=True)
    expected_background = np.broadcast_to(backgrounds[:, None, None], model.shape)
    np.testing.assert_allclose(model, expected_background, atol=1e-5)
    expected = np.zeros_like(pixels)
    expected[:, 8, 8] = 5.0
    expected[:, 0, 0] = np.nan
    np.testing.assert_allclose(result, expected, atol=1e-5, equal_nan=True)
    assert np.isnan(result[:, 0, 0]).all()
    assert result_header["BITPIX"] == -32 and model_header["BITPIX"] == -32
    assert result_header["EXPTIME"] == model_header["EXPTIME"] == 60


def test_box_size_scales_from_original_pixels_to_preview(tmp_path):
    y, x = np.mgrid[0:16, 0:16]
    pixels = (0.5 + 0.03 * x - 0.02 * y + 0.002 * (x - 7) ** 2).astype(np.float32)
    ctx = _context(tmp_path, pixels, box_size=16, original_size=(32, 32))
    extraction.execute(ctx)

    model = fits.getdata(ctx.output_path(extraction.BACKGROUND))
    _, expected = extraction.process(pixels, box_size=8)
    _, unscaled = extraction.process(pixels, box_size=16)
    np.testing.assert_allclose(model, expected, atol=1e-6)
    assert not np.allclose(model, unscaled)


def test_background_extraction_rejects_bayer_and_invalid_inputs(tmp_path):
    pixels = np.ones((8, 8), dtype=np.float32)
    with pytest.raises(ValueError, match="Debayer"):
        extraction.execute(_context(tmp_path, pixels, bayer=True))
    with pytest.raises(ValueError, match="grayscale or RGB"):
        extraction.process(np.ones((2, 8, 8), dtype=np.float32))
    with pytest.raises(ValueError, match="positive"):
        extraction.process(pixels, box_size=0)


def test_background_extraction_node_declaration():
    assert extraction.NODE.node_id == "AstroPhotoBackgroundExtractionV2"
    assert extraction.NODE.category.en == "Background"
    assert extraction.NODE.category.zh == "背景"
    assert [parameter.id for parameter in extraction.NODE.parameters] == ["box_size"]
    assert extraction.BOX_SIZE.default == 128
    assert [port.id for port in extraction.NODE.outputs] == ["result", "background"]
    assert any(isinstance(component, Slider) for component in extraction.NODE.components)
    assert any(isinstance(component, Preview) for component in extraction.NODE.components)
    assert extraction.NODE.execution is not None and extraction.NODE.execution.require_same_size
