"""Check Gaussian spatial filtering, input parameters, and execution guards."""

import numpy
import pytest
from scipy.ndimage import gaussian_filter

from astrophoto_software.basic_nodes.nodes.detail import gaussian_denoise
from astrophoto_software.basic_nodes.nodes.detail.gaussian_denoise import (
    denoise_gaussian_image,
)


def test_gaussian_matches_independent_spatial_kernel():
    """Match an independently computed separable Gaussian impulse response."""
    source_image_pixels = numpy.zeros((9, 9), dtype=numpy.float32)
    source_image_pixels[4, 4] = 4.0
    kernel_pixel_offsets = numpy.arange(-3, 4)
    gaussian_kernel_weights = numpy.exp(
        -0.5 * (kernel_pixel_offsets / 0.8) ** 2
    )
    gaussian_kernel_weights /= gaussian_kernel_weights.sum()
    expected_image_pixels = numpy.zeros_like(source_image_pixels)
    expected_image_pixels[1:8, 1:8] = 4.0 * numpy.outer(
        gaussian_kernel_weights, gaussian_kernel_weights
    )

    actual_image_pixels = denoise_gaussian_image(
        source_image_pixels, 0.8
    )

    numpy.testing.assert_allclose(
        actual_image_pixels, expected_image_pixels, rtol=0, atol=1e-6
    )
    assert actual_image_pixels.dtype == numpy.float32


def test_gaussian_filters_rgb_planes_independently_without_clipping():
    """Filter RGB planes independently without clipping signed or high values."""
    source_image_pixels = numpy.empty((3, 9, 9), dtype=numpy.float32)
    source_image_pixels[0] = -3.0
    source_image_pixels[1] = 0.0
    source_image_pixels[2] = 7.0
    source_image_pixels[:, 4, 4] += 4.0

    actual_image_pixels = denoise_gaussian_image(
        source_image_pixels, 0.8
    )
    expected_image_pixels = numpy.stack(
        [
            gaussian_filter(
                source_channel_pixels, sigma=0.8, mode="reflect"
            )
            for source_channel_pixels in source_image_pixels
        ]
    )

    numpy.testing.assert_allclose(
        actual_image_pixels, expected_image_pixels, rtol=0, atol=1e-6
    )
    assert actual_image_pixels[0, 0, 0] == -3.0
    assert actual_image_pixels[2, 4, 4] > 7.0


def test_execute_preserves_gaussian_parameter(detail_node_runner):
    """Pass the Gaussian sigma parameter through node execution.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    source_image_pixels = numpy.random.default_rng(7).normal(
        size=(11, 11)
    ).astype(numpy.float32)

    actual_image_pixels = detail_node_runner(
        gaussian_denoise, source_image_pixels, sigma=2.0
    )

    numpy.testing.assert_allclose(
        actual_image_pixels,
        denoise_gaussian_image(source_image_pixels, 2.0),
        rtol=0,
        atol=1e-6,
    )
    assert not numpy.allclose(
        actual_image_pixels,
        denoise_gaussian_image(source_image_pixels, 1.0),
    )


def test_execute_rejects_nonfinite_pixels(detail_node_runner):
    """Reject NaN source pixels before Gaussian filtering.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    source_image_pixels = numpy.zeros((5, 5), dtype=numpy.float32)
    source_image_pixels[2, 2] = numpy.nan

    with pytest.raises(ValueError, match="finite"):
        detail_node_runner(gaussian_denoise, source_image_pixels)


def test_execute_rejects_bayer_mosaic(detail_node_runner):
    """Reject an undebayered Bayer mosaic before Gaussian filtering.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    with pytest.raises(ValueError, match="Bayer"):
        detail_node_runner(
            gaussian_denoise,
            numpy.zeros((5, 5), dtype=numpy.float32),
            fits_header_values={"BAYERPAT": "RGGB"},
        )
