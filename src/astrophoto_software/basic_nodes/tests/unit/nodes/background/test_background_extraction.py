"""Check per-plane photutils background extraction and mesh dimensions."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import NodeContext, Preview, Slider
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.background import background_extraction as extraction


def _context(tmp_path, pixels, box_size=8, bayer=False):
    source = tmp_path / "input.fits"
    header = fits.Header({"ROWORDER": "TOP-DOWN", "EXPTIME": 60})
    if bayer:
        header["BAYERPAT"] = "RGGB"
    fits.writeto(source, pixels, header, overwrite=True)
    return NodeContext(
        {extraction.IMAGE: source, extraction.BOX_SIZE: box_size},
        {
            extraction.RESULT: (tmp_path / "result.fits",),
            extraction.BACKGROUND: (tmp_path / "background.fits",),
        },
        BasicNodesEnvironment(),
        lambda: None,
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


def test_box_size_preserves_input_pixels(tmp_path):
    y, x = np.mgrid[0:16, 0:16]
    pixels = (0.5 + 0.03 * x - 0.02 * y + 0.002 * (x - 7) ** 2).astype(np.float32)
    ctx = _context(tmp_path, pixels, box_size=16)
    extraction.execute(ctx)

    model = fits.getdata(ctx.output_path(extraction.BACKGROUND))
    _, smaller = extraction.process(pixels, box_size=8)
    _, expected = extraction.process(pixels, box_size=16)
    np.testing.assert_allclose(model, expected, atol=1e-6)
    assert not np.allclose(model, smaller)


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


def test_mesh_uses_actual_width_and_height(tmp_path, monkeypatch):
    sizes = []

    def model(plane, box):
        sizes.append(box)
        return np.zeros_like(plane)

    monkeypatch.setattr(extraction, "_background_model", model)
    extraction.execute(_context(tmp_path, np.ones((130, 160), dtype="f4"), box_size=128))
    assert sizes == [(128, 128)]
