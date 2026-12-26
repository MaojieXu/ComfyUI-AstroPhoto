"""Synthetic star field shared by Basic Nodes registration tests."""

import numpy
import pytest
from scipy.ndimage import gaussian_filter


@pytest.fixture
def synthetic_star_field():
    """Generate a deterministic Float32 star field with faint background noise."""
    random_number_generator = numpy.random.default_rng(784)
    star_intensity_points = numpy.zeros((256, 256))
    star_y_coordinates, star_x_coordinates = random_number_generator.integers(
        18, 238, size=(2, 34)
    )
    star_intensity_points[star_y_coordinates, star_x_coordinates] = (
        random_number_generator.uniform(4, 12, size=len(star_y_coordinates))
    )
    return (
        gaussian_filter(star_intensity_points, 1.8)
        + random_number_generator.normal(0.02, 0.0005, star_intensity_points.shape)
    ).astype("f4")
