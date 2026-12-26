"""Check Gaussian spatial filtering, input parameters, and execution guards."""

import numpy
from scipy.ndimage import gaussian_filter

from astrophoto_software.basic_nodes.nodes.detail.gaussian_denoise import (
    GAUSSIAN_DENOISE_NODE_DEFINITION,
    apply_gaussian_filter,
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

    actual_image_pixels = apply_gaussian_filter(source_image_pixels, 0.8)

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

    actual_image_pixels = apply_gaussian_filter(source_image_pixels, 0.8)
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


def test_execute_preserves_gaussian_parameter(run_image_filter):
    """Pass the Gaussian sigma parameter through node execution."""
    source_image_pixels = numpy.random.default_rng(7).normal(
        size=(11, 11)
    ).astype(numpy.float32)

    actual_image_pixels = run_image_filter(GAUSSIAN_DENOISE_NODE_DEFINITION, source_image_pixels, sigma=2.0)

    numpy.testing.assert_allclose(
        actual_image_pixels,
        apply_gaussian_filter(source_image_pixels, 2.0),
        rtol=0,
        atol=1e-6,
    )
    assert not numpy.allclose(
        actual_image_pixels,
        apply_gaussian_filter(source_image_pixels, 1.0),
    )
