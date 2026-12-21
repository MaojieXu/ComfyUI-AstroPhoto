"""Validate RGB matrix order."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.color.merge_rgb import process


def test_merge_preserves_channel_rows():
    red = np.array([[1, 2], [3, 4]], dtype=np.float32)
    green = red + 10
    blue = red + 20
    result = process(red, green[::-1], blue)
    np.testing.assert_array_equal(result[0], red)
    np.testing.assert_array_equal(result[1], green[::-1])
    np.testing.assert_array_equal(result[2], blue)


def test_merge_rejects_non_monochrome_and_shape_mismatch():
    image = np.zeros((2, 3), dtype=np.float32)
    with pytest.raises(ValueError, match="monochrome"):
        process(image, np.zeros((3, 2, 3), dtype=np.float32), image)
    with pytest.raises(ValueError, match="differs"):
        process(image, np.zeros((3, 2), dtype=np.float32), image)
