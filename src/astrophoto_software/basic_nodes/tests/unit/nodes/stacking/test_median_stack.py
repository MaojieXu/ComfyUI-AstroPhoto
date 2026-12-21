"""Check median integration ignores invalid samples without moving valid data."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.stacking.median_stack import combine


def test_median_stack_uses_valid_samples():
    block = np.stack(
        [
            np.array([[1.0, 1.0], [3.0, np.nan]], dtype=np.float32),
            np.array([[3.0, 5.0], [5.0, 7.0]], dtype=np.float32),
            np.array([[9.0, np.nan], [9.0, 9.0]], dtype=np.float32),
        ]
    )
    result, auxiliary = combine(block)
    assert auxiliary is None
    np.testing.assert_allclose(result, [[3.0, 3.0], [5.0, 8.0]], equal_nan=True)


def test_median_stack_requires_minimum_valid_frames():
    block = np.array(
        [
            [[1.0, 1.0], [1.0, np.nan]],
            [[3.0, np.nan], [3.0, 3.0]],
            [[5.0, 5.0], [5.0, 5.0]],
        ],
        dtype=np.float32,
    )
    result, _ = combine(block, min_valid_frames=3)
    np.testing.assert_allclose(result, [[3.0, np.nan], [3.0, np.nan]], equal_nan=True)
    assert result.dtype == np.float32


def test_median_stack_rejects_nonpositive_minimum():
    with pytest.raises(ValueError, match="at least one valid frame"):
        combine(np.ones((2, 2, 2), dtype=np.float32), min_valid_frames=0)
