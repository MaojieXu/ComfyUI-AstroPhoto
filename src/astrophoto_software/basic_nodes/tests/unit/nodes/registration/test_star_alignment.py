"""Measure registration errors independently of FITS serialization."""

import numpy as np
import pytest
from astrophoto.node_sdk import RectSelector, Select, Slider
from scipy.ndimage import maximum_filter, rotate
from scipy.spatial import cKDTree

from astrophoto_software.basic_nodes.nodes.registration.star_alignment import NODE, align


def _centers(plane):
    return np.argwhere((maximum_filter(plane, 9) == plane) & (plane > 0.15))


@pytest.mark.parametrize("angle", [0, 2])
def test_fixed_reference(stars, angle):
    shifted = np.roll(stars, 4, axis=1)
    moving = rotate(shifted, angle, reshape=False) if angle else shifted
    rgb = np.stack([moving, moving * 2, moving * 3])
    data, gaps = align(
        rgb,
        np.stack([stars] * 3),
        scale=1,
        max_control_points=40,
        detection_sigma=4.0,
        min_area=4,
    )
    assert gaps.shape == stars.shape and set(np.unique(gaps)) == {0, 1}
    np.testing.assert_array_equal(np.isnan(data).all(axis=0), gaps == 1)

    expected = _centers(stars)
    assert len(expected) >= 20
    for gain, plane in enumerate(data, 1):
        measured = _centers(plane / gain)
        distances, _ = cKDTree(measured).query(expected)
        assert np.median(distances) <= 0.5
        assert np.max(distances) <= 1.5


def test_fill_policies(stars):
    moving = rotate(stars, 4, reshape=False)
    kwargs = {"scale": 1, "max_control_points": 40, "detection_sigma": 4.0, "min_area": 4}
    nan_data, nan_mask = align(moving, stars, **kwargs)
    zero_data, zero_mask = align(moving, stars, fill_policy="zero", **kwargs)
    median_data, median_mask = align(moving, stars, fill_policy="median", **kwargs)
    gaps = nan_mask > 0
    assert gaps.any() and (~gaps).any()
    np.testing.assert_array_equal(nan_mask, zero_mask)
    np.testing.assert_array_equal(nan_mask, median_mask)
    np.testing.assert_array_equal(np.isnan(nan_data), gaps)
    assert np.all(zero_data[gaps] == 0)
    assert np.isfinite(median_data).all()
    np.testing.assert_allclose(zero_data[~gaps], nan_data[~gaps])
    np.testing.assert_allclose(median_data[~gaps], nan_data[~gaps])
    np.testing.assert_allclose(median_data[gaps], np.median(moving), atol=1e-5)


def test_detection_region_offsets_transform(monkeypatch):
    import astroalign as aa

    class Transform:
        params = np.eye(3)

    seen = {}

    def find_transform(source, target, **kwargs):
        seen["target_shape"] = target.shape
        return Transform(), None

    def apply_transform(transform, source, target, fill_value=None, propagate_mask=False):
        seen["matrix"] = np.asarray(transform.params).copy()
        seen["fill_value"] = fill_value
        return np.zeros(target.shape, dtype=np.float32), np.zeros(target.shape[:2], dtype=bool)

    monkeypatch.setattr(aa, "find_transform", find_transform)
    monkeypatch.setattr(aa, "apply_transform", apply_transform)
    image = np.zeros((3, 10, 12), dtype=np.float32)
    reference = np.zeros((3, 10, 12), dtype=np.float32)
    result, mask = align(
        image,
        reference,
        scale=1,
        max_control_points=10,
        detection_sigma=5.0,
        min_area=4,
        fill_policy="zero",
        detection_region=(2, 3, 4, 5),
    )
    assert seen["target_shape"] == (5, 4, 3)
    assert seen["matrix"][0, 2] == 2
    assert seen["matrix"][1, 2] == 3
    assert seen["fill_value"] == 0.0
    assert result.shape == image.shape
    assert mask.shape == image.shape[1:]


def test_synthetic_stars_with_offset_detection_region(stars):
    shifted = np.roll(stars, 4, axis=1)
    moving = rotate(shifted, 2, reshape=False)
    data, gaps = align(
        moving,
        stars,
        scale=1,
        max_control_points=40,
        detection_sigma=4.0,
        min_area=4,
        detection_region=(48, 40, 160, 160),
    )
    assert gaps.shape == stars.shape
    np.testing.assert_array_equal(np.isnan(data), gaps == 1)
    expected = _centers(stars)
    measured = _centers(data)
    distances, _ = cKDTree(measured).query(expected)
    assert np.median(distances) <= 0.5
    assert np.max(distances) <= 1.5


def test_new_registration_controls_and_parameter_order():
    parameters = NODE.parameters
    assert [parameter.id for parameter in parameters][-2:] == ["fill_policy", "detection_region"]
    assert parameters[-1].relative_to is NODE.inputs[1]
    controls = {component.bind.id: component for component in NODE.components if isinstance(component, (RectSelector, Select, Slider))}
    assert isinstance(controls["fill_policy"], Select)
    assert controls["fill_policy"].advanced
    assert isinstance(controls["detection_region"], RectSelector)
