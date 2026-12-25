"""Check crop coordinates and channel behaviour."""

import numpy
import pytest

from astrophoto_software.basic_nodes.nodes.geometry.crop import crop_image_rectangle


def test_crop_uses_xy_coordinates_on_the_last_two_axes():
    """Crop last spatial axes without changing channel count or values."""
    source_image_pixels = numpy.arange(
        3 * 5 * 8, dtype=numpy.float32
    ).reshape(3, 5, 8)
    numpy.testing.assert_array_equal(
        crop_image_rectangle(source_image_pixels, (3, 1, 4, 2)),
        source_image_pixels[:, 1:3, 3:7],
    )
    numpy.testing.assert_array_equal(
        crop_image_rectangle(source_image_pixels, None),
        source_image_pixels,
    )
    with pytest.raises(ValueError, match="exceeds"):
        crop_image_rectangle(source_image_pixels, (5, 1, 4, 2))
