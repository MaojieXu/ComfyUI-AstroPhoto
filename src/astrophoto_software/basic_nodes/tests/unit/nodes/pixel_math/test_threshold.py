"""Check threshold inclusion, binary masks and retained values."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.pixel_math.threshold import process


def test_binary_and_keep_modes():
    pixels = np.array([-1.0, 0.0, 0.5, 1.0], dtype=np.float32)
    np.testing.assert_array_equal(process(pixels, 0.5, "binary", True), [0, 0, 1, 1])
    np.testing.assert_array_equal(process(pixels, 0.5, "binary", False), [0, 0, 0, 1])
    np.testing.assert_array_equal(process(pixels, 0.5, "keep", True), [0, 0, 0.5, 1])
    assert process(pixels, 0.5, "keep", False).dtype == np.float32
