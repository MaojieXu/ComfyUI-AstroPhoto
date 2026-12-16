"""Check pixel coordinates and channel independence in memory."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.spatial import crop, subtract_points


def test_crop_uses_xy_coordinates_on_the_last_two_axes():
    image = np.arange(3 * 5 * 8).reshape(3, 5, 8)
    np.testing.assert_array_equal(crop(image, (3, 1, 4, 2)), image[:, 1:3, 3:7])
    with pytest.raises(ValueError, match="exceeds"):
        crop(image, (5, 1, 4, 2))


def test_subtract_points_uses_a_separate_level_per_channel():
    rgb = np.arange(36).reshape(3, 3, 4)
    result = subtract_points(rgb, [(1, 0), (3, 2)])
    np.testing.assert_array_equal(result, np.broadcast_to(rgb[0] - 6, rgb.shape))
