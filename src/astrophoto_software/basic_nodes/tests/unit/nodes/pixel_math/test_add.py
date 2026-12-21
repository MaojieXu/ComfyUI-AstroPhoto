"""Check pixel-wise addition and original dimension validation inputs."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.pixel_math.add import process


def test_add_sums_matching_images():
    left = np.arange(12, dtype=np.float32).reshape(3, 4)
    right = np.full((3, 4), 0.5, dtype=np.float32)
    np.testing.assert_array_equal(process(left, right), left + right)


def test_add_rejects_shape_mismatch():
    with pytest.raises(ValueError, match="matching"):
        process(np.zeros((2, 3), dtype=np.float32), np.zeros((3, 2), dtype=np.float32))
