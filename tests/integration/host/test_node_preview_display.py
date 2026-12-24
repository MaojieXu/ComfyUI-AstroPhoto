from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from astrophoto.services.media.pixels import PixelFrame
from astrophoto.services.nodes.preview.display import render_pixels
from astrophoto.services.nodes.preview.frames import convert_fits, image_size, integer_range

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


def test_working_float_preserves_signed_and_hdr_samples(tmp_path: Path) -> None:
    original = tmp_path / "hdr.fits"
    working = tmp_path / "working.fits"
    pixels = np.broadcast_to(np.array([-0.25, 0.5, 1.75])[:, None, None], (3, 6, 8))
    write_fits(original, pixels)
    convert_fits(original, working)
    data, header = read_fits(working, header=True)
    assert header["BITPIX"] == -32
    np.testing.assert_allclose(data, pixels)


def test_calibration_and_blank_survive_conversion(tmp_path: Path) -> None:
    original = tmp_path / "calibrated.fits"
    working = tmp_path / "working.fits"
    write_scaled_integer(original, np.array([[-60, 1, -1]], dtype=np.int16), fits.Header({"BLANK": -1, "BUNIT": "K"}), 2)
    convert_fits(original, working)
    data, header = read_fits(working, header=True)
    assert header["BITPIX"] == -32 and header["BUNIT"] == "K"
    assert not {"BZERO", "BSCALE", "BLANK"}.intersection(header)
    np.testing.assert_allclose(data, [[-20, 102, np.nan]])


def test_physical_unit_prevents_unsigned_normalization(tmp_path: Path) -> None:
    original = tmp_path / "temperature.fits"
    working = tmp_path / "working.fits"
    write_fits(original, np.array([[1, 32768]], dtype=np.uint16), header=fits.Header({"BUNIT": "K"}))
    convert_fits(original, working)
    data, header = read_fits(working, header=True)
    assert header["BUNIT"] == "K"
    np.testing.assert_array_equal(data, [[1, 32768]])


def decode(frame: PixelFrame) -> NDArray[np.uint16]:
    pixels = np.frombuffer(frame.data, dtype=np.uint16)
    assert pixels.size == frame.width * frame.height * frame.channels
    shape = (frame.height, frame.width, 3) if frame.channels == 3 else (frame.height, frame.width)
    return pixels.reshape(shape)


@pytest.mark.parametrize("top_down", [False, True])
def test_linear_pixels_respect_scale_blank_and_row_order(tmp_path: Path, top_down: bool) -> None:
    source = tmp_path / "scaled.fits"
    header = fits.Header({"BLANK": -1})
    if top_down:
        header["ROWORDER"] = "TOP-DOWN"
    write_scaled_integer(source, np.array([[0, 50, -1], [75, 100, 25]], dtype=np.int16), header, 2)

    frame, independent = render_pixels(source, mode="none", linked=True, display_range=(100, 300))
    assert (frame.width, frame.height, frame.channels, independent) == (3, 2, 1, False)
    expected = np.array([[0, 32768, 0], [49151, 65535, 16384]], dtype=np.uint16)
    displayed = expected if top_down else expected[::-1]
    np.testing.assert_array_equal(decode(frame), displayed)
    assert frame.data == displayed.tobytes()


@pytest.mark.parametrize(("mode", "background"), [("normal", round(0.25 * 65535)), ("strong", round(0.45 * 65535))])
def test_shared_baseline_and_channel_mismatch(tmp_path: Path, mode: str, background: int) -> None:
    baseline = tmp_path / "baseline.fits"
    result = tmp_path / "result.fits"
    mono = np.array([[0.1, 0.2, 0.3]], dtype=np.float32)
    write_fits(baseline, mono * 2)
    write_fits(result, mono * 4)
    frame, independent = render_pixels(result, mode=mode, linked=True, baseline=baseline, display_range=(0, 4), baseline_range=(0, 2))
    assert not independent
    assert (frame.width, frame.height, frame.channels) == (3, 1, 1)
    assert decode(frame)[0, 1] == background
    shifted, _ = render_pixels(result, mode=mode, linked=True, baseline=baseline, display_range=(0, 2), baseline_range=(0, 2))
    assert decode(shifted)[0, 1] > background

    rgb = tmp_path / "rgb.fits"
    write_fits(rgb, np.stack([mono, mono + 0.2, mono + 0.4]))
    separated, independent = render_pixels(rgb, mode=mode, linked=False, baseline=baseline)
    linked, _ = render_pixels(rgb, mode=mode, linked=True)
    assert independent
    assert (separated.width, separated.height, separated.channels) == (3, 1, 3)
    assert len(separated.data) == 18
    np.testing.assert_array_equal(decode(separated)[0, 1], [background] * 3)
    assert np.unique(decode(linked)[0, 1]).size == 3


@pytest.mark.parametrize(("pattern", "period"), [("RGGB", 2), ("GRBGGB" * 6, 6)])
def test_convert_fits_preserves_cfa_physical_values_nan_and_wcs(tmp_path: Path, pattern: str, period: int) -> None:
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
    convert_fits(source, destination)

    assert image_size(source) == (4 * period, 2 * period)
    assert image_size(destination) == image_size(source)
    data, working_header = read_fits(destination, header=True)
    assert working_header["BITPIX"] == -32
    assert working_header["ROWORDER"] == "TOP-DOWN"
    assert working_header["BAYERPAT"] == pattern
    assert not {"BSCALE", "BZERO", "BLANK"}.intersection(working_header)
    expected = raw.astype(np.float32) * 3 + 100
    expected[raw == -1] = np.nan
    np.testing.assert_array_equal(data, expected)
    world_before = WCS(header).pixel_to_world_values(2.5, 0.5)
    world_after = WCS(working_header).pixel_to_world_values(2.5, 0.5)
    np.testing.assert_allclose(world_after, world_before, atol=1e-10, rtol=0)


def test_convert_float_rgb_preserves_grid_with_nonfinite_neighbors(tmp_path: Path) -> None:
    source = tmp_path / "rgb.fits"
    destination = tmp_path / "preview.fits"
    mono = np.array([[0.25, np.nan], [np.inf, 0.25]], dtype=np.float32)
    write_fits(source, np.stack([mono, mono * 2, np.full_like(mono, np.nan)]))
    convert_fits(source, destination)

    data, _ = read_fits(destination, header=True)
    np.testing.assert_array_equal(data[:, 0, 0], [0.25, 0.5, np.nan])
    frame, _ = render_pixels(destination, mode="none", linked=False)
    assert (frame.width, frame.height, frame.channels) == (2, 2, 3)
    np.testing.assert_array_equal(decode(frame)[1, 0], [16384, 32768, 0])
    np.testing.assert_array_equal(decode(frame)[0, 0], [0, 0, 0])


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


def test_unsigned_display_and_unchanged_wcs(tmp_path: Path) -> None:
    source = tmp_path / "unsigned.fits"
    destination = tmp_path / "preview.fits"
    data = np.tile(np.array([0, 16384, 32768, 49152, 65535], dtype=np.uint16), (7, 1))
    header = fits.Header(
        {"CTYPE1": "LINEAR", "CTYPE2": "LINEAR", "CRPIX1": 3, "CRPIX2": 4, "CD1_1": 1, "CD1_2": 0.3, "CD2_1": 0.2, "CD2_2": 2}
    )
    write_fits(source, data, header=header)
    frame, _ = render_pixels(source, mode="none", linked=True)
    assert (frame.width, frame.height, frame.channels) == (5, 7, 1)
    np.testing.assert_array_equal(decode(frame)[0], [0, 16384, 32768, 49152, 65535])

    convert_fits(source, destination)
    assert image_size(destination) == (5, 7)
    _, working_header = read_fits(destination, header=True)
    world_before = WCS(header).pixel_to_world_values(3.25, 2.125)
    world_after = WCS(working_header).pixel_to_world_values(3.25, 2.125)
    np.testing.assert_allclose(world_after, world_before, atol=1e-10, rtol=0)
