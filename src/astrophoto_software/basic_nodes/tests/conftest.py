"""Synthetic images and FITS writers shared by Basic Nodes tests."""

import numpy
import pytest
from astropy.io import fits
from scipy.ndimage import gaussian_filter


@pytest.fixture
def write_synthetic_fits(tmp_path):
    """Return a helper that writes Float32 image pixels to a synthetic FITS file.

    Args:
        tmp_path: Pytest temporary directory that receives generated FITS files.
    """

    def save_synthetic_image(
        output_file_name,
        synthetic_image_pixels,
        row_order_name="TOP-DOWN",
        exposure_time_seconds=30,
    ):
        """Write one synthetic image array with explicit ordering and exposure metadata.

        Args:
            output_file_name: File name created inside the pytest temporary directory.
            synthetic_image_pixels: Numeric image samples converted to Float32 for FITS storage.
            row_order_name: FITS ROWORDER value describing display orientation.
            exposure_time_seconds: Exposure time stored in the EXPTIME header card.

        Returns:
            String path of the written synthetic FITS file.
        """
        output_filesystem_path = tmp_path / output_file_name
        output_filesystem_path.parent.mkdir(exist_ok=True, parents=True)
        fits_header_values = fits.Header(
            {
                "ROWORDER": row_order_name,
                "EXPTIME": exposure_time_seconds,
                "BUNIT": "adu",
            }
        )
        fits.writeto(
            output_filesystem_path,
            numpy.asarray(synthetic_image_pixels, dtype=numpy.float32),
            fits_header_values,
        )
        return str(output_filesystem_path)

    return save_synthetic_image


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


@pytest.fixture
def synthetic_sky_gradient():
    """Generate a deterministic Float32 sky plane with two linear gradients."""
    grid_y_coordinates, grid_x_coordinates = numpy.mgrid[-1:1:64j, -1:1:64j]
    return (
        0.2 + 0.02 * grid_x_coordinates - 0.03 * grid_y_coordinates
    ).astype("f4")
