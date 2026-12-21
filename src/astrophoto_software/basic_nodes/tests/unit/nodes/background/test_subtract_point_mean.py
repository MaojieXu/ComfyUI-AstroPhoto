"""Check per-channel point means and display-coordinate selection."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.background.subtract_point_mean import process


def test_subtract_points_uses_a_separate_level_per_channel():
    rgb = np.arange(36, dtype=np.float32).reshape(3, 3, 4)
    result = process(rgb, [(1, 0), (3, 2)])
    levels = np.array([rgb[channel, 0, 1] + rgb[channel, 2, 3] for channel in range(3)]) / 2
    expected = rgb - levels[:, None, None]
    np.testing.assert_array_equal(result, expected)


def test_subtract_points_requires_a_sample():
    with pytest.raises(ValueError, match="sample point"):
        process(np.zeros((3, 4), dtype=np.float32), ())
