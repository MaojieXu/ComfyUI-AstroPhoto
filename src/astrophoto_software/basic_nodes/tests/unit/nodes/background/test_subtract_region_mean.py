"""Check per-channel subtraction of a selected region mean."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.background.subtract_region_mean import process


def test_region_mean_is_independent_for_each_channel():
    rgb = np.arange(36, dtype=np.float32).reshape(3, 3, 4)
    area = (1, 0, 2, 2)
    selected = rgb[:, 0:2, 1:3]
    expected = rgb - selected.mean(axis=(-2, -1), keepdims=True)
    np.testing.assert_array_equal(process(rgb, area), expected)


def test_empty_reference_uses_the_full_image():
    rgb = np.arange(24, dtype=np.float32).reshape(3, 2, 4)
    expected = rgb - rgb.mean(axis=(-2, -1), keepdims=True)
    np.testing.assert_array_equal(process(rgb, None), expected)
