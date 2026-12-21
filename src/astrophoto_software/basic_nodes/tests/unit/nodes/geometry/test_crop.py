"""Check crop coordinates and channel behaviour."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.geometry.crop import process


def test_crop_uses_xy_coordinates_on_the_last_two_axes():
    image = np.arange(3 * 5 * 8, dtype=np.float32).reshape(3, 5, 8)
    np.testing.assert_array_equal(process(image, (3, 1, 4, 2)), image[:, 1:3, 3:7])
    np.testing.assert_array_equal(process(image, None), image)
    with pytest.raises(ValueError, match="exceeds"):
        process(image, (5, 1, 4, 2))
