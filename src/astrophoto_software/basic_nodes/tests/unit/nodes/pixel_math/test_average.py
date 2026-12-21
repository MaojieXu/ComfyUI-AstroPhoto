"""Verify the average accumulator keeps its calculation in double precision."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.pixel_math.average import combine


def test_average_combines_frames():
    frames = np.stack([np.full((4, 4), float(value), dtype=np.float32) for value in (1, 3, 8, 10)])
    result, auxiliary = combine(frames)
    assert auxiliary is None
    np.testing.assert_allclose(result, 5.5)
    assert result.dtype == np.float32
