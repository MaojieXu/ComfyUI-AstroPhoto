"""Small arrays shared by the independent node algorithm tests."""

import numpy
import pytest


@pytest.fixture
def curve_sample_values():
    """Return normalized sample levels spanning below-zero and above-one values."""
    return numpy.array([-1.0, 0.0, 0.001, 0.1, 0.5, 1.0, 1.2])


@pytest.fixture
def synthetic_rgb_sky(synthetic_sky_gradient):
    """Return a three-channel RGB image built from a synthetic sky gradient."""
    return numpy.stack(
        [
            synthetic_sky_gradient,
            synthetic_sky_gradient * 2,
            synthetic_sky_gradient * 3,
        ]
    )


@pytest.fixture
def noisy_image_pixels():
    """Return a deterministic noisy plane with one bright edge and one hot pixel."""
    noisy_plane_pixels = numpy.random.default_rng(38).normal(
        0.15, 0.01, (64, 64)
    ).astype("f4")
    noisy_plane_pixels[:, 32:] += 0.6
    noisy_plane_pixels[40, 15] = 1.0
    return noisy_plane_pixels
