"""Check spatial median filtering, input parameters, and execution guards."""

import numpy
import pytest
from scipy.ndimage import median_filter as reference_median_filter

from astrophoto_software.basic_nodes.nodes.detail import median_filter
from astrophoto_software.basic_nodes.nodes.detail.median_filter import (
    filter_median_image,
)


def test_median_filter_matches_independent_spatial_windows():
    """Match independently filtered spatial median windows on three channels."""
    base_pixel_values = numpy.array(
        [
            [-2.0, 1.0, 7.0, 0.0, 3.0, -1.0, 4.0],
            [5.0, 0.0, 9.0, 2.0, -2.0, 6.0, 1.0],
            [1.0, 8.0, 0.0, 4.0, 7.0, 2.0, -3.0],
            [6.0, -1.0, 3.0, 12.0, 1.0, 5.0, 0.0],
            [0.0, 4.0, 2.0, 1.0, 9.0, -2.0, 3.0],
            [7.0, 2.0, -4.0, 5.0, 0.0, 3.0, 6.0],
            [-1.0, 3.0, 1.0, 6.0, 4.0, 8.0, 2.0],
        ],
        dtype=numpy.float32,
    )
    source_image_pixels = numpy.stack(
        [base_pixel_values - 2.0, base_pixel_values, base_pixel_values + 4.0]
    )

    actual_filtered_pixels = filter_median_image(source_image_pixels, 5)
    expected_filtered_pixels = numpy.stack(
        [
            reference_median_filter(
                source_channel_pixels, size=5, mode="reflect"
            )
            for source_channel_pixels in source_image_pixels
        ]
    )

    numpy.testing.assert_array_equal(
        actual_filtered_pixels, expected_filtered_pixels
    )
    assert actual_filtered_pixels.dtype == numpy.float32
    assert actual_filtered_pixels.min() < 0.0
    assert actual_filtered_pixels.max() > 1.0


def test_execute_preserves_median_parameter(detail_node_runner):
    """Pass the selected median kernel size through node execution.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    source_image_pixels = numpy.random.default_rng(11).integers(
        -3, 10, size=(9, 9)
    ).astype(numpy.float32)

    actual_filtered_pixels = detail_node_runner(
        median_filter, source_image_pixels, size="7"
    )

    numpy.testing.assert_array_equal(
        actual_filtered_pixels,
        filter_median_image(source_image_pixels, 7),
    )
    assert not numpy.array_equal(
        actual_filtered_pixels,
        filter_median_image(source_image_pixels, 5),
    )


def test_execute_rejects_nonfinite_pixels(detail_node_runner):
    """Reject NaN source pixels before median filtering.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    source_image_pixels = numpy.zeros((5, 5), dtype=numpy.float32)
    source_image_pixels[2, 2] = numpy.nan

    with pytest.raises(ValueError, match="finite"):
        detail_node_runner(median_filter, source_image_pixels)


def test_execute_rejects_bayer_mosaic(detail_node_runner):
    """Reject an undebayered Bayer mosaic before median filtering.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    with pytest.raises(ValueError, match="Bayer"):
        detail_node_runner(
            median_filter,
            numpy.zeros((5, 5), dtype=numpy.float32),
            fits_header_values={"BAYERPAT": "RGGB"},
        )
