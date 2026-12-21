"""Check the four RGGB sample positions and mosaic validation."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.color.split_planes import split


def test_split_uses_rggb_positions():
    mosaic = np.arange(2 * 3, dtype=np.float32).reshape(2, 3)
    red, green_1, green_2, blue = split(mosaic)
    np.testing.assert_array_equal(red, [[0, 2]])
    np.testing.assert_array_equal(green_1, [[1]])
    np.testing.assert_array_equal(green_2, [[3, 5]])
    np.testing.assert_array_equal(blue, [[4]])


def test_split_requires_a_2d_mosaic_at_least_two_pixels_wide():
    with pytest.raises(ValueError, match="2D RGGB"):
        split(np.zeros((3, 2, 2), dtype=np.float32))
    with pytest.raises(ValueError, match="2D RGGB"):
        split(np.zeros((4, 1), dtype=np.float32))
