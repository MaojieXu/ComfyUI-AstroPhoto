import os
from io import BytesIO

import numpy as np
import pytest
from astropy.io import fits
from PIL import Image

from astrophoto.core.errors import StorageError
from astrophoto.workflow.preview.stretch import render_preview_png


def _read_png(png):
    with Image.open(BytesIO(png)) as image:
        return np.array(image)


def test_comparison_reuses_settings_and_source_pixels(tmp_path):
    source = tmp_path / "before.fit"
    output = tmp_path / "after.fit"
    values = np.linspace(0.02, 0.04, 128, dtype=np.float32).reshape(8, 16)
    rgb = np.stack((values, values + 0.03, values + 0.06))
    fits.writeto(source, rgb)
    fits.writeto(output, rgb + 0.04)
    original = source.read_bytes(), output.read_bytes()

    before, independent = render_preview_png(source, linked=False)
    linked, shared = render_preview_png(source, linked=True)
    after, reused = render_preview_png(output, stretch=independent)

    assert len(shared.curves) == 1
    assert len(independent.curves) == 3
    assert np.ptp(np.median(_read_png(before), axis=(0, 1))) <= 1
    assert np.ptp(np.median(_read_png(linked), axis=(0, 1))) > 25
    assert reused is independent
    assert np.median(_read_png(after)) > np.median(_read_png(before))
    assert (source.read_bytes(), output.read_bytes()) == original


@pytest.mark.parametrize("factor", (1, 2, 4, 8))
def test_render_factors_do_not_change_calibration(tmp_path, factor):
    path = tmp_path / "frame.fit"
    fits.writeto(path, np.arange(31 * 17, dtype=np.uint16).reshape(31, 17))

    png, stretch = render_preview_png(path, resize_factor=factor)
    _, full = render_preview_png(path)

    assert _read_png(png).shape == (round(31 / factor), round(17 / factor))
    assert stretch == full


def test_scaled_integer_matches_float_and_masks_blank(tmp_path):
    integer = tmp_path / "integer.fit"
    floating = tmp_path / "float.fit"
    raw = np.array([[-32768, 20, 22], [10, 13, 15]], dtype=np.int16)
    hdu = fits.PrimaryHDU(raw)
    hdu.header.update(BSCALE=2, BZERO=100, BLANK=-32768, ROWORDER="TOP-DOWN")
    hdu.writeto(integer)
    physical = (2 * raw.astype(np.float64) + 100) / 65535
    physical[0, 0] = np.nan
    fits.writeto(floating, physical[::-1])

    first, stretch = render_preview_png(integer)
    second, _ = render_preview_png(floating, stretch=stretch)

    assert np.array_equal(_read_png(first), _read_png(second))
    assert _read_png(first)[0, 0] == 0
    assert _read_png(first)[0, 2] > _read_png(first)[1, 0]


def test_faint_float_signal_retains_visible_contrast(tmp_path):
    path = tmp_path / "frame.fit"
    fits.writeto(path, np.linspace(1e-8, 1.1e-8, 64, dtype=np.float32).reshape(8, 8))

    png, _ = render_preview_png(path)
    pixels = _read_png(png)

    assert np.ptp(pixels) > 50
    assert 62 <= np.median(pixels) <= 65


def test_display_stretch_can_be_disabled_without_changing_fits(tmp_path):
    path = tmp_path / "linear.fit"
    fits.writeto(path, np.array([[0.0, 0.25, 0.5, 1.0]], dtype=np.float32))
    original = path.read_bytes()
    png, curve = render_preview_png(path, auto_stretch=False)
    assert _read_png(png).tolist() == [[0, 64, 128, 255]]
    assert len(curve.curves) == 1
    assert path.read_bytes() == original


def test_compressed_extension_and_nonfinite_preview(tmp_path):
    path = tmp_path / "frame.fit"
    frame = fits.CompImageHDU(np.array([[np.nan, np.inf, -np.inf, 0.5]]), compression_type="GZIP_1", quantize_level=0)
    with fits.HDUList([fits.PrimaryHDU(), frame]) as hdus:
        hdus.writeto(path)

    png, stretch = render_preview_png(path)

    assert stretch.channels == 1
    assert _read_png(png).tolist() == [[0, 0, 0, 128]]


def test_before_without_finite_samples_is_rejected(tmp_path):
    path = tmp_path / "blank.fit"
    fits.writeto(path, np.full((4, 4), np.nan))

    with pytest.raises(StorageError, match="No finite FITS samples") as caught:
        render_preview_png(path)

    path.unlink()
    assert caught.value.code == "FITS_INVALID"


@pytest.mark.parametrize(("value", "code"), [(0.0, 0), (0.25, 64), (1.0, 255)])
def test_constant_sample_preserves_nominal_brightness(tmp_path, value, code):
    path = tmp_path / "constant.fit"
    fits.writeto(path, np.full((4, 4), value))

    png, _ = render_preview_png(path)

    assert np.all(_read_png(png) == code)


def test_saturated_frame_keeps_white_and_black_apart(tmp_path):
    path = tmp_path / "saturated.fit"
    values = np.ones((16, 16), dtype=np.float32)
    values[0, :] = 0.5
    fits.writeto(path, values)

    png, _ = render_preview_png(path)
    pixels = _read_png(png)

    # ROWORDER defaults to BOTTOM-UP, so the dark source row is displayed at the bottom.
    assert np.all(pixels[:15] == 255)
    assert np.all(pixels[15] == 0)


def test_changed_source_is_rejected(tmp_path):
    path = tmp_path / "frame.fit"
    fits.writeto(path, np.zeros((4, 4), dtype=np.float32))
    calls = 0

    def checkpoint():
        nonlocal calls
        calls += 1
        if calls == 2:
            stat = path.stat()
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns - 1_000_000))

    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        render_preview_png(path, checkpoint=checkpoint)


def test_cancelled_render_releases_file_while_error_is_retained(tmp_path):
    path = tmp_path / "frame.fit"
    fits.writeto(path, np.zeros((3, 4, 4), dtype=np.float32))
    calls = 0

    def checkpoint():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise StorageError("OPERATION_CANCELLED")

    with pytest.raises(StorageError, match="OPERATION_CANCELLED") as caught:
        render_preview_png(path, checkpoint=checkpoint)

    path.unlink()
    assert caught.value.code == "OPERATION_CANCELLED"
