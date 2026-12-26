"""Verify FITS conversion, display ranges, CFA grids, and WCS preservation."""

from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy
import pytest
from numpy.typing import NDArray

from astrophoto.core.constants import FITS_BLOCK_SIZE_BYTES
from astrophoto.services.media.pixels import PixelFrameBuffer
from astrophoto.services.nodes.preview.display import render_preview_pixels
from astrophoto.services.nodes.preview.frames import (
    convert_fits_working_file,
    inspect_preview_input,
    open_fits_image,
    resolve_integer_sample_range,
)

FITS_IO_MODULE = import_module("astropy.io.fits")
WCS_TRANSFORM_CLASS = import_module("astropy.wcs").WCS
write_fits_pixels_callback: Callable[..., None] = FITS_IO_MODULE.writeto
read_fits_pixels_callback: Callable[..., tuple[NDArray[numpy.float32], Any]] = FITS_IO_MODULE.getdata


def write_scaled_fits_file(
    fits_filesystem_path: Path,
    stored_pixel_values: NDArray[numpy.int16],
    fits_header_values: Any,
    stored_scale_factor: int,
) -> None:
    """Write integer FITS samples with explicit scaling and blank metadata.

    Args:
        fits_filesystem_path: Destination path for the scaled FITS file.
        stored_pixel_values: Integer samples stored before FITS scaling.
        fits_header_values: Template header receiving scaling and blank keys.
        stored_scale_factor: BSCALE factor applied to stored samples.
    """
    primary_fits_hdu = FITS_IO_MODULE.PrimaryHDU(stored_pixel_values, header=fits_header_values)
    primary_fits_hdu.header["BSCALE"] = stored_scale_factor
    primary_fits_hdu.header["BZERO"] = 100
    write_primary_hdu_callback: Callable[[Path], None] = primary_fits_hdu.writeto
    write_primary_hdu_callback(fits_filesystem_path)


def test_working_float_conversion_preserves_signed_and_hdr_samples(
    tmp_path: Path,
) -> None:
    """Decode signed scaled float samples into a working float32 FITS grid."""
    original_fits_path = tmp_path / "hdr.fits"
    working_fits_path = tmp_path / "working.fits"
    signed_pixel_values = numpy.broadcast_to(numpy.array([-0.25, 0.5, 1.75])[:, None, None], (3, 6, 8))
    write_fits_pixels_callback(original_fits_path, signed_pixel_values)
    convert_fits_working_file(original_fits_path, working_fits_path)
    working_pixel_values, working_header_values = read_fits_pixels_callback(working_fits_path, header=True)
    assert working_header_values["BITPIX"] == -32
    numpy.testing.assert_allclose(working_pixel_values, signed_pixel_values)


@pytest.mark.parametrize(("image_width_pixels", "expected_block_count"), [(719, 2), (720, 2), (721, 3)])
def test_working_float_reservation_and_normalized_camera_samples(tmp_path, image_width_pixels, expected_block_count):
    """Reserve whole FITS blocks for float32 samples and reuse an unscaled working file."""
    camera_source_path = tmp_path / "camera.fits"
    converted_working_path = tmp_path / "working.fits"
    camera_sample_codes = numpy.arange(image_width_pixels, dtype=numpy.uint16)[None, :]
    write_fits_pixels_callback(camera_source_path, camera_sample_codes, header=FITS_IO_MODULE.Header({"BUNIT": "ADU"}))
    prepared_source_frame, conversion_size_bytes = inspect_preview_input(camera_source_path)
    assert prepared_source_frame.display_value_bounds == (0.0, 1.0)
    assert conversion_size_bytes == expected_block_count * FITS_BLOCK_SIZE_BYTES
    convert_fits_working_file(camera_source_path, converted_working_path)
    assert converted_working_path.stat().st_size == conversion_size_bytes
    converted_pixel_values, converted_header_values = read_fits_pixels_callback(converted_working_path, header=True)
    assert "BUNIT" not in converted_header_values
    numpy.testing.assert_array_equal(converted_pixel_values, (camera_sample_codes / 65535).astype(numpy.float32))
    assert inspect_preview_input(converted_working_path)[1] == 0


def test_conversion_preserves_calibration_and_blank_values(
    tmp_path: Path,
) -> None:
    """Preserve BUNIT while removing integer scaling keys and blank sentinel."""
    calibrated_source_path = tmp_path / "calibrated.fits"
    converted_working_path = tmp_path / "working.fits"
    source_header_values = FITS_IO_MODULE.Header({"BLANK": -1, "BUNIT": "K"})
    write_scaled_fits_file(
        calibrated_source_path,
        numpy.array([[-60, 1, -1]], dtype=numpy.int16),
        source_header_values,
        2,
    )
    convert_fits_working_file(calibrated_source_path, converted_working_path)
    converted_pixel_values, converted_header_values = read_fits_pixels_callback(converted_working_path, header=True)
    assert converted_header_values["BITPIX"] == -32 and converted_header_values["BUNIT"] == "K"
    assert not {"BZERO", "BSCALE", "BLANK"}.intersection(converted_header_values)
    numpy.testing.assert_allclose(converted_pixel_values, [[-20, 102, numpy.nan]])


def test_physical_unit_compensation_prevents_unsigned_normalization(
    tmp_path: Path,
) -> None:
    """Keep physical Kelvin values when unsigned integers would be normalized."""
    temperature_source_path = tmp_path / "temperature.fits"
    converted_working_path = tmp_path / "working.fits"
    source_header_values = FITS_IO_MODULE.Header({"BUNIT": "K"})
    write_fits_pixels_callback(
        temperature_source_path,
        numpy.array([[1, 32768]], dtype=numpy.uint16),
        header=source_header_values,
    )
    convert_fits_working_file(temperature_source_path, converted_working_path)
    converted_pixel_values, converted_header_values = read_fits_pixels_callback(converted_working_path, header=True)
    assert converted_header_values["BUNIT"] == "K"
    numpy.testing.assert_array_equal(converted_pixel_values, [[1, 32768]])


def decode_pixel_frame(
    packed_pixel_frame: PixelFrameBuffer,
) -> NDArray[numpy.uint16]:
    """Decode one mono or RGB pixel frame into its row-major sample grid.

    Args:
        packed_pixel_frame: Packed uint16 samples and their image dimensions.

    Returns:
        Row-major pixel array matching the frame's channel layout.
    """
    frame_pixel_buffer = numpy.frombuffer(packed_pixel_frame.packed_pixel_bytes, dtype=numpy.uint16)
    assert frame_pixel_buffer.size == (
        packed_pixel_frame.image_width_pixels * packed_pixel_frame.image_height_pixels * packed_pixel_frame.image_channel_count
    )
    frame_pixel_shape = (
        (packed_pixel_frame.image_height_pixels, packed_pixel_frame.image_width_pixels, 3)
        if packed_pixel_frame.image_channel_count == 3
        else (packed_pixel_frame.image_height_pixels, packed_pixel_frame.image_width_pixels)
    )
    return frame_pixel_buffer.reshape(frame_pixel_shape)


@pytest.mark.parametrize("is_top_down", [False, True])
def test_linear_pixels_respect_scale_blank_and_row_order(tmp_path: Path, is_top_down: bool) -> None:
    """Apply stored scaling, blank handling, and row orientation to pixels."""
    source_fits_path = tmp_path / "scaled.fits"
    source_header_values = FITS_IO_MODULE.Header({"BLANK": -1})
    if is_top_down:
        source_header_values["ROWORDER"] = "TOP-DOWN"
    write_scaled_fits_file(
        source_fits_path,
        numpy.array([[0, 50, -1], [75, 100, 25]], dtype=numpy.int16),
        source_header_values,
        2,
    )

    rendered_pixel_frame, has_independent_channels = render_preview_pixels(
        source_fits_path,
        requested_stretch_mode="none",
        is_channel_linked=True,
        display_value_bounds=(100, 300),
    )
    assert (
        rendered_pixel_frame.image_width_pixels,
        rendered_pixel_frame.image_height_pixels,
        rendered_pixel_frame.image_channel_count,
        has_independent_channels,
    ) == (3, 2, 1, False)
    expected_display_pixels = numpy.array([[0, 32768, 0], [49151, 65535, 16384]], dtype=numpy.uint16)
    displayed_pixel_array = expected_display_pixels if is_top_down else expected_display_pixels[::-1]
    numpy.testing.assert_array_equal(decode_pixel_frame(rendered_pixel_frame), displayed_pixel_array)
    assert rendered_pixel_frame.packed_pixel_bytes == displayed_pixel_array.tobytes()


@pytest.mark.parametrize(
    ("requested_stretch_mode", "expected_background_code"),
    [
        ("normal", round(0.25 * 65535)),
        ("strong", round(0.45 * 65535)),
    ],
)
def test_shared_baseline_and_channel_mismatch(
    tmp_path: Path,
    requested_stretch_mode: str,
    expected_background_code: int,
) -> None:
    """Reuse shared baseline curves and report mismatched baseline channels."""
    baseline_fits_path = tmp_path / "baseline.fits"
    result_fits_path = tmp_path / "result.fits"
    mono_pixel_values = numpy.array([[0.1, 0.2, 0.3]], dtype=numpy.float32)
    write_fits_pixels_callback(baseline_fits_path, mono_pixel_values * 2)
    write_fits_pixels_callback(result_fits_path, mono_pixel_values * 4)
    rendered_pixel_frame, has_independent_channels = render_preview_pixels(
        result_fits_path,
        requested_stretch_mode=requested_stretch_mode,
        is_channel_linked=True,
        baseline_frame_or_path=baseline_fits_path,
        display_value_bounds=(0, 4),
        baseline_value_bounds=(0, 2),
    )
    assert not has_independent_channels
    assert (
        rendered_pixel_frame.image_width_pixels,
        rendered_pixel_frame.image_height_pixels,
        rendered_pixel_frame.image_channel_count,
    ) == (3, 1, 1)
    assert decode_pixel_frame(rendered_pixel_frame)[0, 1] == expected_background_code
    shifted_display_frame, _ = render_preview_pixels(
        result_fits_path,
        requested_stretch_mode=requested_stretch_mode,
        is_channel_linked=True,
        baseline_frame_or_path=baseline_fits_path,
        display_value_bounds=(0, 2),
        baseline_value_bounds=(0, 2),
    )
    assert decode_pixel_frame(shifted_display_frame)[0, 1] > expected_background_code

    rgb_fits_path = tmp_path / "rgb.fits"
    rgb_pixel_values = numpy.stack(
        [
            mono_pixel_values,
            mono_pixel_values + 0.2,
            mono_pixel_values + 0.4,
        ]
    )
    write_fits_pixels_callback(rgb_fits_path, rgb_pixel_values)
    separated_display_frame, has_independent_channels = render_preview_pixels(
        rgb_fits_path,
        requested_stretch_mode=requested_stretch_mode,
        is_channel_linked=False,
        baseline_frame_or_path=baseline_fits_path,
    )
    linked_display_frame, _ = render_preview_pixels(
        rgb_fits_path,
        requested_stretch_mode=requested_stretch_mode,
        is_channel_linked=True,
    )
    assert has_independent_channels
    assert (
        separated_display_frame.image_width_pixels,
        separated_display_frame.image_height_pixels,
        separated_display_frame.image_channel_count,
    ) == (3, 1, 3)
    assert len(separated_display_frame.packed_pixel_bytes) == 18
    numpy.testing.assert_array_equal(
        decode_pixel_frame(separated_display_frame)[0, 1],
        [expected_background_code] * 3,
    )
    assert numpy.unique(decode_pixel_frame(linked_display_frame)[0, 1]).size == 3


@pytest.mark.parametrize(
    ("source_bayer_pattern", "bayer_pattern_period"),
    [("RGGB", 2), ("GRBGGB" * 6, 6)],
)
def test_fits_conversion_preserves_cfa_values_nan_and_wcs(tmp_path: Path, source_bayer_pattern: str, bayer_pattern_period: int) -> None:
    """Preserve CFA geometry, physical values, blank NaNs, and WCS after conversion."""
    cfa_source_path = tmp_path / "cfa.fits"
    converted_working_path = tmp_path / "preview.fits"
    phase_pixel_values = numpy.arange(bayer_pattern_period**2, dtype=numpy.int16).reshape(bayer_pattern_period, bayer_pattern_period)
    phase_pixel_values[0, 0] = -1
    raw_integer_values = numpy.tile(phase_pixel_values, (2, 4))
    source_header_values = FITS_IO_MODULE.Header(
        {
            "BAYERPAT": source_bayer_pattern,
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
    write_scaled_fits_file(
        cfa_source_path,
        raw_integer_values,
        source_header_values,
        3,
    )
    convert_fits_working_file(cfa_source_path, converted_working_path)

    with open_fits_image(cfa_source_path) as source_fits_hdu, open_fits_image(converted_working_path) as converted_fits_hdu:
        assert (
            source_fits_hdu.shape[-1],
            source_fits_hdu.shape[-2],
        ) == (
            4 * bayer_pattern_period,
            2 * bayer_pattern_period,
        )
        assert converted_fits_hdu.shape[-2:] == (
            source_fits_hdu.shape[-2],
            source_fits_hdu.shape[-1],
        )
    converted_pixel_values, converted_header_values = read_fits_pixels_callback(converted_working_path, header=True)
    assert converted_header_values["BITPIX"] == -32
    assert converted_header_values["ROWORDER"] == "TOP-DOWN"
    assert converted_header_values["BAYERPAT"] == source_bayer_pattern
    assert not {"BSCALE", "BZERO", "BLANK"}.intersection(converted_header_values)
    expected_converted_values = raw_integer_values.astype(numpy.float32) * 3 + 100
    expected_converted_values[raw_integer_values == -1] = numpy.nan
    numpy.testing.assert_array_equal(converted_pixel_values, expected_converted_values)
    source_world_values = WCS_TRANSFORM_CLASS(source_header_values).pixel_to_world_values(2.5, 0.5)
    converted_world_values = WCS_TRANSFORM_CLASS(converted_header_values).pixel_to_world_values(2.5, 0.5)
    numpy.testing.assert_allclose(
        converted_world_values,
        source_world_values,
        atol=1e-10,
        rtol=0,
    )


def test_float_rgb_conversion_preserves_grid_with_nonfinite_neighbors(
    tmp_path: Path,
) -> None:
    """Preserve float RGB grid values when illuminated neighbors are non-finite."""
    rgb_source_path = tmp_path / "rgb.fits"
    converted_working_path = tmp_path / "preview.fits"
    mono_pixel_values = numpy.array([[0.25, numpy.nan], [numpy.inf, 0.25]], dtype=numpy.float32)
    write_fits_pixels_callback(
        rgb_source_path,
        numpy.stack(
            [
                mono_pixel_values,
                mono_pixel_values * 2,
                numpy.full_like(mono_pixel_values, numpy.nan),
            ]
        ),
    )
    convert_fits_working_file(rgb_source_path, converted_working_path)

    converted_rgb_values, _ = read_fits_pixels_callback(converted_working_path, header=True)
    numpy.testing.assert_array_equal(converted_rgb_values[:, 0, 0], [0.25, 0.5, numpy.nan])
    rendered_display_frame, _ = render_preview_pixels(
        converted_working_path,
        requested_stretch_mode="none",
        is_channel_linked=False,
    )
    assert (
        rendered_display_frame.image_width_pixels,
        rendered_display_frame.image_height_pixels,
        rendered_display_frame.image_channel_count,
    ) == (2, 2, 3)
    numpy.testing.assert_array_equal(
        decode_pixel_frame(rendered_display_frame)[1, 0],
        [16384, 32768, 0],
    )
    numpy.testing.assert_array_equal(
        decode_pixel_frame(rendered_display_frame)[0, 0],
        [0, 0, 0],
    )


@pytest.mark.parametrize(
    (
        "fits_bitpix_value",
        "stored_scale_factor",
        "stored_zero_value",
        "expected_physical_bounds",
    ),
    [
        (8, 1, 0, (0, 255)),
        (16, 1, 32768, (0, 65535)),
        (16, -2, 10, (-65524, 65546)),
        (-32, 1, 0, None),
    ],
)
def test_physical_integer_samples_exclude_float_display_defaults(
    fits_bitpix_value,
    stored_scale_factor,
    stored_zero_value,
    expected_physical_bounds,
):
    """Return integer-domain physical bounds and no bounds for float FITS."""
    source_header_values = FITS_IO_MODULE.Header(
        {
            "BITPIX": fits_bitpix_value,
            "BSCALE": stored_scale_factor,
            "BZERO": stored_zero_value,
        }
    )
    assert resolve_integer_sample_range(source_header_values) == expected_physical_bounds


def test_unsigned_display_preserves_wcs_after_conversion(
    tmp_path: Path,
) -> None:
    """Show unsigned display codes and preserve WCS after working conversion."""
    unsigned_source_path = tmp_path / "unsigned.fits"
    converted_working_path = tmp_path / "preview.fits"
    unsigned_pixel_values = numpy.tile(
        numpy.array([0, 16384, 32768, 49152, 65535], dtype=numpy.uint16),
        (7, 1),
    )
    source_header_values = FITS_IO_MODULE.Header(
        {
            "CTYPE1": "LINEAR",
            "CTYPE2": "LINEAR",
            "CRPIX1": 3,
            "CRPIX2": 4,
            "CD1_1": 1,
            "CD1_2": 0.3,
            "CD2_1": 0.2,
            "CD2_2": 2,
        }
    )
    write_fits_pixels_callback(
        unsigned_source_path,
        unsigned_pixel_values,
        header=source_header_values,
    )
    rendered_display_frame, _ = render_preview_pixels(
        unsigned_source_path,
        requested_stretch_mode="none",
        is_channel_linked=True,
    )
    assert (
        rendered_display_frame.image_width_pixels,
        rendered_display_frame.image_height_pixels,
        rendered_display_frame.image_channel_count,
    ) == (5, 7, 1)
    numpy.testing.assert_array_equal(
        decode_pixel_frame(rendered_display_frame)[0],
        [0, 16384, 32768, 49152, 65535],
    )

    convert_fits_working_file(unsigned_source_path, converted_working_path)
    with open_fits_image(converted_working_path) as converted_fits_hdu:
        assert (
            converted_fits_hdu.shape[-1],
            converted_fits_hdu.shape[-2],
        ) == (5, 7)
    _, converted_header_values = read_fits_pixels_callback(converted_working_path, header=True)
    source_world_values = WCS_TRANSFORM_CLASS(source_header_values).pixel_to_world_values(3.25, 2.125)
    converted_world_values = WCS_TRANSFORM_CLASS(converted_header_values).pixel_to_world_values(3.25, 2.125)
    numpy.testing.assert_allclose(
        converted_world_values,
        source_world_values,
        atol=1e-10,
        rtol=0,
    )
