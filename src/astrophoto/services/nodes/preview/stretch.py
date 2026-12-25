"""8- and 16-bit node preview curves and finite-weight linear resampling."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy
from numpy.typing import NDArray
from PIL import Image

from ..working_fits import FitsSampleScaleProcessor

type PixelArrayAlias = NDArray[numpy.generic]


@dataclass(frozen=True, slots=True)
class ChannelStretchParameters:
    """Black, white, and midpoint levels for one display channel."""

    black_display_level: float
    white_display_level: float
    midtone_display_level: float


EXTREME_STRETCH_TARGET = 0.45
LINEAR_CHANNEL_STRETCH = ChannelStretchParameters(0.0, 1.0, 0.5)


def _calculate_display_curve(finite_pixel_values: NDArray[numpy.float64], target_midtone_level: float) -> ChannelStretchParameters:
    """Calculate robust black, white, and midpoint levels from sampled pixel values.

    Args:
        finite_pixel_values: Floating-point pixel samples before display mapping.
        target_midtone_level: Requested nonlinear midpoint level.

    Returns:
        Display-only channel curve parameters.
    """
    finite_sample_values = finite_pixel_values[numpy.isfinite(finite_pixel_values)]
    if not finite_sample_values.size:
        raise ValueError("No finite FITS samples for display stretch")
    if finite_sample_values.min() == finite_sample_values.max():
        return LINEAR_CHANNEL_STRETCH
    median_sample_value, highlight_sample_value = numpy.quantile(finite_sample_values, (0.5, 0.999))
    median_absolute_deviation = numpy.median(numpy.abs(finite_sample_values - median_sample_value))
    robust_sigma_value = (
        max(1.4826 * median_absolute_deviation, abs(numpy.spacing(median_sample_value)) * 8, 1e-12)
        if median_absolute_deviation
        else max(1 / 255, abs(numpy.spacing(median_sample_value)) * 8)
    )
    if target_midtone_level == EXTREME_STRETCH_TARGET:
        # Sacrifice highlight detail only in the diagnostic display.
        black_display_level, white_display_level = (
            median_sample_value - 3 * robust_sigma_value,
            min(
                median_sample_value + 5 * robust_sigma_value,
                max(1.0, highlight_sample_value, median_sample_value + robust_sigma_value),
            ),
        )
    else:
        black_display_level, white_display_level = (
            median_sample_value - 2.8 * robust_sigma_value,
            max(1.0, highlight_sample_value, median_sample_value + robust_sigma_value),
        )
    background_fraction_value = numpy.clip(
        (median_sample_value - black_display_level) / (white_display_level - black_display_level), 0.0, 1.0
    )
    midtone_display_level = (
        background_fraction_value
        * (1 - target_midtone_level)
        / (target_midtone_level + background_fraction_value * (1 - 2 * target_midtone_level))
    )
    floating_point_epsilon = numpy.finfo(numpy.float64).eps
    return ChannelStretchParameters(
        float(black_display_level),
        float(white_display_level),
        float(numpy.clip(midtone_display_level, floating_point_epsilon, 1 - floating_point_epsilon)),
    )


def _calculate_sample_stride_pixels(pixel_extent_count: int) -> int:
    """Choose an odd sample stride that preserves both CFA phases."""
    # An odd stride samples both phases of a 2x2 CFA.
    return max(1, round(pixel_extent_count / 256)) | 1


def calculate_channel_statistics(
    source_pixel_planes: PixelArrayAlias,
    sample_scale_value: FitsSampleScaleProcessor,
    is_channel_linked: bool,
    target_midtone_level: float,
) -> tuple[ChannelStretchParameters, ...]:
    """Calculate shared or per-channel display curves from sampled planes.

    Args:
        source_pixel_planes: Channel, height, and width pixel planes.
        sample_scale_value: Conversion from stored samples to display values.
        is_channel_linked: Whether all channels share one curve.
        target_midtone_level: Requested nonlinear midpoint level.

    Returns:
        One shared curve or one curve per image channel.
    """
    image_height_pixels, image_width_pixels = source_pixel_planes.shape[-2:]
    sampled_pixel_values = sample_scale_value.apply_sample_scale(
        source_pixel_planes[
            :,
            :: _calculate_sample_stride_pixels(image_height_pixels),
            :: _calculate_sample_stride_pixels(image_width_pixels),
        ]
    )
    return (
        (_calculate_display_curve(sampled_pixel_values, target_midtone_level),)
        if is_channel_linked
        else tuple(
            _calculate_display_curve(sampled_channel_values, target_midtone_level) for sampled_channel_values in sampled_pixel_values
        )
    )


def _apply_display_curve(
    working_pixel_values: NDArray[numpy.generic],
    selected_channel_curve: ChannelStretchParameters,
    curve_value_span: float,
    denominator_row_buffer: NDArray[numpy.generic],
    output_maximum_code: int = 65535,
) -> None:
    """Apply one display curve in place using a reusable denominator buffer.

    Args:
        working_pixel_values: Mutable display values for the current rows.
        selected_channel_curve: Black, white, and midpoint levels to apply.
        curve_value_span: White minus black level.
        denominator_row_buffer: Reusable denominator row buffer.
        output_maximum_code: Largest integer display code.
    """
    working_pixel_values[~numpy.isfinite(working_pixel_values)] = selected_channel_curve.black_display_level
    with numpy.errstate(over="ignore"):
        working_pixel_values -= selected_channel_curve.black_display_level
        working_pixel_values /= curve_value_span
    numpy.clip(working_pixel_values, 0, 1, out=working_pixel_values)
    midtone_display_level = selected_channel_curve.midtone_display_level
    denominator_linear_scale = 1 - 2 * midtone_display_level
    denominator_row_values = denominator_row_buffer[: working_pixel_values.shape[0]]
    numpy.multiply(working_pixel_values, denominator_linear_scale, out=denominator_row_values)
    numpy.add(denominator_row_values, midtone_display_level, out=denominator_row_values)
    numpy.multiply(working_pixel_values, output_maximum_code * (1 - midtone_display_level), out=working_pixel_values)
    numpy.divide(working_pixel_values, denominator_row_values, out=working_pixel_values)


def _encode_linear_pixel_bytes(source_pixel_values: PixelArrayAlias, target_pixel_bytes: NDArray[numpy.uint8]) -> None:
    """Encode identity-linear samples into byte pixels without changing rounding.

    Args:
        source_pixel_values: Row-first floating-point pixel values.
        target_pixel_bytes: Destination byte buffer for encoded pixels.
    """
    # The identity midtone cancels the denominator. Keep float64 through
    # rounding, including values adjacent to half-code boundaries.
    row_block_size_rows = 8
    scratch_pixel_values = numpy.empty_like(source_pixel_values[:row_block_size_rows], dtype=numpy.float64, order="C")
    finite_sample_masks = numpy.empty_like(scratch_pixel_values, dtype=bool)
    for row_start_index in range(0, len(source_pixel_values), row_block_size_rows):
        source_row_values = source_pixel_values[row_start_index : row_start_index + row_block_size_rows]
        clamped_sample_values = scratch_pixel_values[: len(source_row_values)]
        row_finite_masks = finite_sample_masks[: len(source_row_values)]
        numpy.isfinite(source_row_values, out=row_finite_masks)
        numpy.clip(source_row_values, 0, 1, dtype=numpy.float64, out=clamped_sample_values)
        if not row_finite_masks.all():
            numpy.logical_not(row_finite_masks, out=row_finite_masks)
            clamped_sample_values[row_finite_masks] = 0
        clamped_sample_values *= 255
        numpy.rint(clamped_sample_values, out=clamped_sample_values)
        target_pixel_bytes[row_start_index : row_start_index + row_block_size_rows] = clamped_sample_values


def _encode_stretched_pixel_rows(
    source_pixel_values: PixelArrayAlias,
    output_pixel_bytes: PixelArrayAlias,
    selected_channel_curve: ChannelStretchParameters,
) -> None:
    """Encode stretched source rows into a byte-pixel output plane.

    Args:
        source_pixel_values: Row-first floating-point pixel values.
        output_pixel_bytes: Destination byte plane for encoded pixels.
        selected_channel_curve: Display curve applied to each row.
    """
    scratch_pixel_values = numpy.empty_like(source_pixel_values[:8], dtype=numpy.float64, order="C")
    denominator_row_buffer = numpy.empty_like(scratch_pixel_values)
    for row_start_index in range(0, len(source_pixel_values), 8):
        source_row_values = source_pixel_values[row_start_index : row_start_index + 8]
        stretched_row_values = scratch_pixel_values[: len(source_row_values)]
        stretched_row_values[:] = source_row_values
        _apply_display_curve(
            stretched_row_values,
            selected_channel_curve,
            selected_channel_curve.white_display_level - selected_channel_curve.black_display_level,
            denominator_row_buffer,
            255,
        )
        numpy.rint(stretched_row_values, out=stretched_row_values)
        output_pixel_bytes[row_start_index : row_start_index + 8] = stretched_row_values


def render_preview_panel(
    source_pixel_planes: PixelArrayAlias,
    display_channel_stretches: tuple[ChannelStretchParameters, ...],
    is_top_down: bool,
    sample_scale_value: FitsSampleScaleProcessor,
    target_pixel_dimensions: tuple[int, int],
    *,
    is_byte_output: bool = False,
) -> NDArray[numpy.uint16] | NDArray[numpy.uint8]:
    """Map display values once, preserving fractional codes through any resizing.

    Args:
        source_pixel_planes: Channel, height, and width pixel planes.
        display_channel_stretches: Curves applied to the display planes.
        is_top_down: Whether rows are already ordered top down.
        sample_scale_value: Conversion from stored samples to display values.
        target_pixel_dimensions: Output width and height in pixels.
        is_byte_output: Whether to encode 8-bit rather than 16-bit pixels.

    Returns:
        Display-encoded pixel panel in the requested output layout.
    """
    image_channel_count, image_height_pixels, image_width_pixels = source_pixel_planes.shape
    rendered_pixel_values = numpy.empty(
        (target_pixel_dimensions[1], target_pixel_dimensions[0], image_channel_count),
        dtype=numpy.uint8 if is_byte_output else numpy.uint16,
    )
    is_full_size_image = target_pixel_dimensions == (image_width_pixels, image_height_pixels)
    is_identity_linear_curve = display_channel_stretches == (LINEAR_CHANNEL_STRETCH,)
    is_identity_sample_scale = sample_scale_value == FitsSampleScaleProcessor(1, 0, None)
    if is_byte_output and is_top_down and is_full_size_image and is_identity_linear_curve and is_identity_sample_scale:
        packed_channel_pixels = source_pixel_planes.transpose(1, 2, 0)
        if packed_channel_pixels.size >= 8_000_000:
            # Disjoint row views share only the read-only input.
            with ThreadPoolExecutor(max_workers=4) as panel_render_executor:
                list(
                    panel_render_executor.map(
                        _encode_linear_pixel_bytes,
                        numpy.array_split(packed_channel_pixels, 4),
                        numpy.array_split(rendered_pixel_values, 4),
                    )
                )
        else:
            _encode_linear_pixel_bytes(packed_channel_pixels, rendered_pixel_values)
        return rendered_pixel_values[:, :, 0] if image_channel_count == 1 else rendered_pixel_values
    if is_byte_output and is_top_down and is_full_size_image and is_identity_sample_scale and source_pixel_planes.size >= 8_000_000:
        packed_channel_pixels = source_pixel_planes.transpose(1, 2, 0)
        with ThreadPoolExecutor(4) as panel_render_executor:
            if len(display_channel_stretches) == 1:
                list(
                    panel_render_executor.map(
                        _encode_stretched_pixel_rows,
                        numpy.array_split(packed_channel_pixels, 4),
                        numpy.array_split(rendered_pixel_values, 4),
                        display_channel_stretches * 4,
                    )
                )
            else:
                list(
                    panel_render_executor.map(
                        _encode_stretched_pixel_rows,
                        source_pixel_planes,
                        rendered_pixel_values.transpose(2, 0, 1),
                        display_channel_stretches,
                    )
                )
        return rendered_pixel_values[:, :, 0] if image_channel_count == 1 else rendered_pixel_values
    denominator_row_buffer = numpy.empty((min(image_height_pixels, 64), image_width_pixels), dtype=numpy.float64)
    for channel_ordinal_index, input_channel_plane in enumerate(source_pixel_planes):
        selected_channel_curve = display_channel_stretches[min(channel_ordinal_index, len(display_channel_stretches) - 1)]
        target_channel_values = rendered_pixel_values[:, :, channel_ordinal_index]
        is_resize_required = target_pixel_dimensions != (image_width_pixels, image_height_pixels)
        mapped_channel_values = (
            numpy.empty((image_height_pixels, image_width_pixels), dtype=numpy.float32)
            if is_resize_required
            else target_channel_values
        )
        oriented_output_rows = mapped_channel_values if is_top_down else mapped_channel_values[::-1]
        for row_start_index in range(0, image_height_pixels, 64):
            sampled_window_values = sample_scale_value.apply_sample_scale(input_channel_plane[row_start_index : row_start_index + 64])
            _apply_display_curve(
                sampled_window_values,
                selected_channel_curve,
                selected_channel_curve.white_display_level - selected_channel_curve.black_display_level,
                denominator_row_buffer,
                255 if is_byte_output else 65535,
            )
            if not is_resize_required:
                numpy.rint(sampled_window_values, out=sampled_window_values)
            oriented_output_rows[row_start_index : row_start_index + 64] = sampled_window_values
        if is_resize_required:
            resized_display_image = Image.fromarray(mapped_channel_values).resize(target_pixel_dimensions, Image.Resampling.BILINEAR)
            target_channel_values[:] = numpy.rint(numpy.asarray(resized_display_image))
    return rendered_pixel_values[:, :, 0] if image_channel_count == 1 else rendered_pixel_values
