"""Check scaling in the input's physical range."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.pixel_math.multiply import process


@pytest.mark.parametrize("factor", [0.0, 0.5, 2.0])
def test_unclipped_scaling(factor):
    pixels = np.array([[-3, 0, 0.5], [1, 2, 65535]], dtype=np.float32)
    original = pixels.copy()
    result = process(pixels, factor)
    np.testing.assert_array_equal(result, original * factor)
    np.testing.assert_array_equal(pixels, original)
