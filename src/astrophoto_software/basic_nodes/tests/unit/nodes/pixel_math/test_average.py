"""Verify the average accumulator keeps its calculation in double precision."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.pixel_math.average import combine


def test_average_combines_frames():
    frames = np.stack([np.full((4, 4), float(value), dtype=np.float32) for value in (1, 3, 8, 10)])
    result, auxiliary = combine(frames)
    assert auxiliary is None
    np.testing.assert_allclose(result, 5.5)
    assert result.dtype == np.float32


def test_average_propagates_invalid_pixels_by_default():
    frames = np.array([[1.0, np.nan, np.inf], [3.0, 4.0, 6.0]], dtype=np.float32)
    result, auxiliary = combine(frames)
    assert auxiliary is None
    np.testing.assert_array_equal(result, [2.0, np.nan, np.inf])


def test_average_can_ignore_invalid_pixels():
    frames = np.array(
        [[1.0, np.nan, np.inf, -np.inf], [3.0, 4.0, 6.0, np.nan]],
        dtype=np.float32,
    )
    original = frames.copy()
    result, auxiliary = combine(frames, ignore_invalid=True)
    assert auxiliary is None
    np.testing.assert_array_equal(result, [2.0, 4.0, 6.0, np.nan])
    assert result.dtype == np.float32
    np.testing.assert_array_equal(frames, original)
