"""Exercise real FITS files without a ComfyUI host."""

from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.services.nodes.preview.frames import image_size
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment


def test_fits_round_trip_preserves_physical_values_and_metadata(tmp_path):
    env = BasicNodesEnvironment()
    source = tmp_path / "source.fit"
    dest = tmp_path / "output.fit"
    data = np.array([[0, 32768], [123, 65535]], dtype=np.uint16)
    fits.writeto(source, data, fits.Header({"EXPTIME": 120.0}))
    pixels, header = env.load(source)
    assert pixels.dtype == np.float32
    np.testing.assert_array_equal(pixels, data)
    header["CHECKSUM"] = "stale"
    header["DATASUM"] = "stale"
    env.save(pixels, header, dest)
    with fits.open(dest, memmap=False) as hdus:
        np.testing.assert_array_equal(hdus[0].data, data)
        assert hdus[0].header["EXPTIME"] == 120
        assert "CHECKSUM" not in hdus[0].header and "DATASUM" not in hdus[0].header


def test_integrate_uses_matrix_order_and_checks_shape(tmp_path, write):
    env = BasicNodesEnvironment()
    data = np.arange(24, dtype=np.float32).reshape(4, 6)
    write("frames/a.fit", data)
    write("frames/b.fit", data, "BOTTOM-UP")
    folder = tmp_path / "frames"

    def combine(block):
        np.testing.assert_array_equal(block[0], block[1])
        return block.mean(axis=0), None

    result, header = env.integrate(folder, lambda: None, combine)
    np.testing.assert_array_equal(result, data)
    assert header["ROWORDER"] == "TOP-DOWN"
    write("frames/c.fit", data[:, :-1])
    with pytest.raises(ValueError, match="c.fit"):
        env.integrate(folder, lambda: None, combine)


def test_integrate_preserves_explicit_sequence_order(write):
    env = BasicNodesEnvironment()
    first = write("ordered/first.fit", np.full((2, 2), 2, dtype=np.float32))
    second = write("ordered/second.fit", np.full((2, 2), 1, dtype=np.float32))
    frames = (Path(second), Path(first))
    seen = []

    def combine(block):
        seen.extend(float(value) for value in block[:, 0, 0])
        return block.mean(axis=0), None

    result, _ = env.integrate(frames, lambda: None, combine)
    assert seen == [1.0, 2.0]
    np.testing.assert_allclose(result, 1.5)


@pytest.mark.parametrize("kind", ["primary", "extension", "compressed"])
def test_image_hdu_selection_and_scaled_sections(tmp_path, kind):
    pixels = np.array([[0, 100], [40000, 65535]], dtype=np.uint16)
    source = tmp_path / "input.fits"
    if kind == "primary":
        fits.writeto(source, pixels)
    else:
        image = fits.ImageHDU if kind == "extension" else fits.CompImageHDU
        fits.HDUList([fits.PrimaryHDU(), fits.BinTableHDU(), image(pixels)]).writeto(source)
    env = BasicNodesEnvironment()
    assert image_size(source) == pixels.shape[::-1]
    data, header = env.load(source)
    np.testing.assert_array_equal(data, pixels)
    stacked, _ = env.integrate([source], lambda: None, lambda block: (block[0], None))
    np.testing.assert_array_equal(stacked, pixels)
    output = tmp_path / "output.fits"
    env.save(data, header, output)
    np.testing.assert_array_equal(fits.getdata(output, ext=0), pixels)


def test_new_grid_keeps_acquisition_without_spatial_claims():
    source = fits.Header({"OBJECT": "M86", "EXPTIME": 60, "CRPIX1": 20, "BAYERPAT": "RGGB", "XBAYROFF": 1})
    header = BasicNodesEnvironment().grid_header(source)
    assert header["OBJECT"] == "M86" and header["EXPTIME"] == 60
    assert not {"CRPIX1", "BAYERPAT", "XBAYROFF"}.intersection(header)
    assert source["CRPIX1"] == 20


def test_fill_missing_keeps_the_original_invalid_mask():
    env = BasicNodesEnvironment()
    pixels = np.array([[1.0, np.nan, 3.0]], dtype=np.float32)
    filled, missing = env.fill_missing(pixels)
    np.testing.assert_array_equal(missing, [[False, True, False]])
    assert np.isfinite(filled).all()
