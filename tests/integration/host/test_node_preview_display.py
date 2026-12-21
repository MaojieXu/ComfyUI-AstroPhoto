from collections.abc import Callable
from importlib import import_module
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import Image

from astrophoto.services.nodes.preview.display import render_png
from astrophoto.services.nodes.preview.frames import image_size, integer_range, reduce_fits

fits = import_module("astropy.io.fits")
WCS = import_module("astropy.wcs").WCS
write_fits: Callable[..., None] = fits.writeto
read_fits: Callable[..., tuple[NDArray[np.float32], Any]] = fits.getdata


def write_scaled_integer(path: Path, pixels: NDArray[np.int16], header: Any, scale: int) -> None:
    hdu = fits.PrimaryHDU(pixels, header=header)
    hdu.header["BSCALE"] = scale
    hdu.header["BZERO"] = 100
    write: Callable[[Path], None] = hdu.writeto
    write(path)


def decode(png: bytes) -> NDArray[np.uint8]:
    with Image.open(BytesIO(png)) as image:
        assert image.format == "PNG"
        return np.array(image, dtype=np.uint8)


@pytest.mark.parametrize("top_down", [False, True])
def test_linear_png_respects_scale_blank_and_row_order(tmp_path: Path, top_down: bool) -> None:
    source = tmp_path / "scaled.fits"
    header = fits.Header({"BLANK": -1})
    if top_down:
        header["ROWORDER"] = "TOP-DOWN"
    write_scaled_integer(source, np.array([[0, 50, -1], [75, 100, 25]], dtype=np.int16), header, 2)

    png, width, height, independent = render_png(source, mode="none", linked=True, edge=3, display_range=(100, 300))
    assert (width, height, independent) == (3, 2, False)
    expected = np.array([[0, 128, 0], [191, 255, 64]])
    np.testing.assert_array_equal(decode(png), expected if top_down else expected[::-1])
    reduced, width, height, _ = render_png(source, mode="none", linked=True, edge=2)
    assert (width, height) == (3, 2)
    assert decode(reduced).shape == (1, 2)


@pytest.mark.parametrize(("mode", "background"), [("normal", 64), ("strong", 191)])
def test_shared_baseline_and_channel_mismatch(tmp_path: Path, mode: str, background: int) -> None:
    baseline = tmp_path / "baseline.fits"
    result = tmp_path / "result.fits"
    mono = np.array([[0.1, 0.2, 0.3]], dtype=np.float32)
    write_fits(baseline, mono * 2)
    write_fits(result, mono * 4)
    png, _, _, independent = render_png(
        result, mode=mode, linked=True, edge=0, baseline=baseline, display_range=(0, 4), baseline_range=(0, 2)
    )
    assert not independent
    assert decode(png)[0, 1] == background
    shifted, _, _, _ = render_png(result, mode=mode, linked=True, edge=0, baseline=baseline, display_range=(0, 2), baseline_range=(0, 2))
    assert decode(shifted)[0, 1] > background

    rgb = tmp_path / "rgb.fits"
    write_fits(rgb, np.stack([mono, mono + 0.2, mono + 0.4]))
    separated, _, _, independent = render_png(rgb, mode=mode, linked=False, edge=0, baseline=baseline)
    linked, _, _, _ = render_png(rgb, mode=mode, linked=True, edge=0)
    assert independent
    np.testing.assert_array_equal(decode(separated)[0, 1], [background] * 3)
    assert np.unique(decode(linked)[0, 1]).size == 3


@pytest.mark.parametrize(("pattern", "period"), [("RGGB", 2), ("GRBGGB" * 6, 6)])
def test_reduce_fits_preserves_cfa_physical_values_nan_and_wcs(tmp_path: Path, pattern: str, period: int) -> None:
    source = tmp_path / "cfa.fits"
    destination = tmp_path / "preview.fits"
    phases = np.arange(period**2, dtype=np.int16).reshape(period, period)
    phases[0, 0] = -1
    raw = np.tile(phases, (2, 4))
    header = fits.Header(
        {
            "BAYERPAT": pattern,
            "ROWORDER": "TOP-DOWN",
            "BLANK": -1,
            "CTYPE1": "RA---TAN",
            "CTYPE2": "DEC--TAN",
            "CRVAL1": 45.0,
            "CRVAL2": 20.0,
            "CRPIX1": 3.0,
            "CRPIX2": 2.0,
            "CD1_1": -0.01,
            "CD1_2": 0.003,
            "CD2_1": 0.002,
            "CD2_2": 0.01,
        }
    )
    write_scaled_integer(source, raw, header, 3)
    reduce_fits(source, destination, 2)

    assert image_size(source) == (4 * period, 2 * period)
    assert image_size(destination) == (2 * period, period)
    data, reduced_header = read_fits(destination, header=True)
    assert reduced_header["BITPIX"] == -32
    assert reduced_header["ROWORDER"] == "TOP-DOWN"
    assert reduced_header["BAYERPAT"] == pattern
    assert not {"BSCALE", "BZERO", "BLANK"}.intersection(reduced_header)
    expected = np.tile(phases.astype(np.float32) * 3 + 100, (1, 2))
    expected[0, ::period] = np.nan
    np.testing.assert_array_equal(data, expected)
    world_before = WCS(header).pixel_to_world_values(2.5, 0.5)
    world_after = WCS(reduced_header).pixel_to_world_values(1, 0)
    np.testing.assert_allclose(world_after, world_before, atol=1e-10, rtol=0)


def test_reduce_float_rgb_ignores_nonfinite_neighbors(tmp_path: Path) -> None:
    source = tmp_path / "rgb.fits"
    destination = tmp_path / "preview.fits"
    mono = np.array([[0.25, np.nan], [np.inf, 0.25]], dtype=np.float32)
    write_fits(source, np.stack([mono, mono * 2, np.full_like(mono, np.nan)]))
    reduce_fits(source, destination, 2)

    data, _ = read_fits(destination, header=True)
    np.testing.assert_array_equal(data[:, 0, 0], [0.25, 0.5, np.nan])
    png, width, height, _ = render_png(destination, mode="none", linked=False, edge=0)
    assert (width, height) == (1, 1)
    np.testing.assert_array_equal(decode(png)[0, 0], [64, 128, 0])


@pytest.mark.parametrize(
    ("bits", "scale", "zero", "expected"),
    [
        (8, 1, 0, (0, 255)),
        (16, 1, 32768, (0, 65535)),
        (16, -2, 10, (-65524, 65546)),
        (-32, 1, 0, None),
    ],
)
def test_physical_integer_domain_is_not_a_float_display_default(bits, scale, zero, expected):
    assert integer_range(fits.Header({"BITPIX": bits, "BSCALE": scale, "BZERO": zero})) == expected


def test_unsigned_display_and_fractional_wcs_strides(tmp_path: Path) -> None:
    source = tmp_path / "unsigned.fits"
    destination = tmp_path / "preview.fits"
    data = np.tile(np.array([0, 16384, 32768, 49152, 65535], dtype=np.uint16), (7, 1))
    header = fits.Header(
        {"CTYPE1": "LINEAR", "CTYPE2": "LINEAR", "CRPIX1": 3, "CRPIX2": 4, "CD1_1": 1, "CD1_2": 0.3, "CD2_1": 0.2, "CD2_2": 2}
    )
    write_fits(source, data, header=header)
    png, _, _, _ = render_png(source, mode="none", linked=True, edge=0)
    np.testing.assert_array_equal(decode(png)[0], [0, 64, 128, 191, 255])

    wcs_warning: type[Warning] = import_module("astropy.utils.exceptions").AstropyUserWarning
    with pytest.warns(wcs_warning, match=r"NAXIS\d+ attribute is not updated"):
        reduce_fits(source, destination, 2)
    assert image_size(destination) == (2, 4)
    _, reduced_header = read_fits(destination, header=True)
    world_before = WCS(header).pixel_to_world_values(3.25, 2.125)
    world_after = WCS(reduced_header).pixel_to_world_values(1, 1)
    np.testing.assert_allclose(world_after, world_before, atol=1e-10, rtol=0)
