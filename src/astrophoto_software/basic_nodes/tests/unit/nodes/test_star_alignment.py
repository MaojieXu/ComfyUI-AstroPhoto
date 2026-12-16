"""Measure registration errors independently of FITS serialization."""

import numpy as np
import pytest
from scipy.ndimage import maximum_filter, rotate
from scipy.spatial import cKDTree

from astrophoto_software.basic_nodes.nodes.star_alignment import align


@pytest.mark.parametrize("angle", [0, 2])
def test_fixed_reference(stars, angle):
    shifted = np.roll(stars, 4, axis=1)
    moving = rotate(shifted, angle, reshape=False) if angle else shifted
    rgb = np.stack([moving, moving * 2, moving * 3])
    data, gaps = align(rgb[:, ::-1], {"ROWORDER": "BOTTOM-UP"}, np.stack([stars] * 3),
                       {"ROWORDER": "TOP-DOWN"}, scale=1, max_control_points=40, detection_sigma=4., min_area=4)
    assert gaps.shape == stars.shape and set(np.unique(gaps)) == {0, 1}
    np.testing.assert_array_equal(np.isnan(data).all(axis=0), gaps == 1)
    # Interpolation clips the brightest values and pads borders. Compare geometry
    # independently on each channel, including fainter stars away from the edge.
    def centers(plane):
        return np.argwhere((maximum_filter(plane, 9) == plane) & (plane > 0.15))

    expected = centers(stars)
    assert len(expected) >= 20
    for gain, plane in enumerate(data, 1):
        measured = centers(plane / gain)
        distances, _ = cKDTree(measured).query(expected)
        assert np.median(distances) <= 0.5
        assert np.max(distances) <= 1.5
