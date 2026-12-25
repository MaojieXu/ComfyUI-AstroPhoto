"""Check Chambolle TV denoising, RGB separation, and execution guards."""

import numpy
import pytest
from skimage.restoration import denoise_tv_chambolle

from astrophoto_software.basic_nodes.nodes.detail import tv_denoise
from astrophoto_software.basic_nodes.nodes.detail.tv_denoise import (
    TV_DENOISE_WEIGHT_PARAMETER,
    denoise_tv_image,
)


def test_tv_denoise_matches_independent_spatial_channels():
    """Match independent Chambolle denoising for each RGB channel."""
    base_pixel_values = numpy.array(
        [
            [-1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0],
            [5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0],
            [-1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0],
            [5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0],
            [-1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0],
            [5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0],
            [-1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0],
            [5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0],
        ],
        dtype=numpy.float32,
    )
    source_image_pixels = numpy.stack(
        [base_pixel_values - 3.0, base_pixel_values, base_pixel_values + 6.0]
    )

    actual_denoised_pixels = denoise_tv_image(source_image_pixels, 0.001)
    expected_denoised_pixels = numpy.stack(
        [
            denoise_tv_chambolle(source_channel_pixels, weight=0.001)
            for source_channel_pixels in source_image_pixels
        ]
    )

    numpy.testing.assert_allclose(
        actual_denoised_pixels,
        expected_denoised_pixels,
        rtol=0,
        atol=1e-6,
    )
    assert actual_denoised_pixels.dtype == numpy.float32
    assert not numpy.allclose(actual_denoised_pixels, source_image_pixels)
    assert actual_denoised_pixels.min() < -1.0
    assert actual_denoised_pixels.max() > 1.0
    assert not numpy.allclose(
        actual_denoised_pixels,
        denoise_tv_image(source_image_pixels, 0.01),
    )


def test_weight_default_and_minimum_execute(detail_node_runner):
    """Execute TV denoising with default and minimum declared weights.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    source_image_pixels = numpy.array(
        [
            [0.0, 5.0, 0.0, 5.0, 0.0],
            [5.0, 0.0, 5.0, 0.0, 5.0],
            [0.0, 5.0, 0.0, 5.0, 0.0],
            [5.0, 0.0, 5.0, 0.0, 5.0],
            [0.0, 5.0, 0.0, 5.0, 0.0],
        ],
        dtype=numpy.float32,
    )
    assert TV_DENOISE_WEIGHT_PARAMETER.default_parameter_value == 0.001
    assert TV_DENOISE_WEIGHT_PARAMETER.minimum_allowed_value == 0.0001
    assert TV_DENOISE_WEIGHT_PARAMETER.parameter_step_increment == 0.0001

    default_denoised_pixels = detail_node_runner(
        tv_denoise, source_image_pixels
    )
    minimum_denoised_pixels = detail_node_runner(
        tv_denoise,
        source_image_pixels,
        weight=TV_DENOISE_WEIGHT_PARAMETER.minimum_allowed_value,
    )

    numpy.testing.assert_allclose(
        default_denoised_pixels,
        denoise_tv_image(source_image_pixels, 0.001),
        rtol=0,
        atol=1e-6,
    )
    numpy.testing.assert_allclose(
        minimum_denoised_pixels,
        denoise_tv_image(source_image_pixels, 0.0001),
        rtol=0,
        atol=1e-6,
    )
    assert not numpy.allclose(
        default_denoised_pixels, minimum_denoised_pixels
    )


def test_execute_rejects_nonfinite_pixels(detail_node_runner):
    """Reject NaN source pixels before total variation denoising.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    source_image_pixels = numpy.zeros((5, 5), dtype=numpy.float32)
    source_image_pixels[2, 2] = numpy.nan

    with pytest.raises(ValueError, match="finite"):
        detail_node_runner(tv_denoise, source_image_pixels)


def test_execute_rejects_bayer_mosaic(detail_node_runner):
    """Reject an undebayered Bayer mosaic before total variation denoising.

    Args:
        detail_node_runner: Fixture that executes one detail node with overrides.
    """
    with pytest.raises(ValueError, match="Bayer"):
        detail_node_runner(
            tv_denoise,
            numpy.zeros((5, 5), dtype=numpy.float32),
            fits_header_values={"BAYERPAT": "RGGB"},
        )
