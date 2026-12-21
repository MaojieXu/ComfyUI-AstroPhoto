"""Check per-channel subtraction of a selected region mean."""

import numpy as np
import pytest
from astrophoto.node_sdk import NumberField, Select, Slider

from astrophoto_software.basic_nodes.nodes.background.subtract_region_mean import NODE, process


@pytest.mark.parametrize("statistic", ["mean", "median"])
def test_uncovered_pixels_do_not_poison_the_background(statistic):
    pixels = np.array([[np.nan, 2.0], [4.0, 6.0]], dtype=np.float32)
    np.testing.assert_array_equal(process(pixels, None, statistic), [[np.nan, -2.0], [0.0, 2.0]])
    with pytest.raises(ValueError, match="finite samples"):
        process(pixels, (0, 0, 1, 1), statistic)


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


def test_region_uses_median_strength_and_offset():
    pixels = np.array([[-5.0, 1.0, 3.0, 4.0], [2.0, 100.0, 5.0, 6.0], [7.0, 8.0, 9.0, 10.0]], dtype=np.float32)
    area = (0, 0, 2, 2)
    median_result = process(pixels, area, statistic="median", strength=0.5, offset=-0.25)
    np.testing.assert_allclose(median_result, pixels - 1.0)
    mean_result = process(pixels, area, statistic="mean", strength=0.5, offset=-0.25)
    np.testing.assert_allclose(mean_result, pixels - 12.5)
    assert median_result.min() < 0


def test_new_region_controls_keep_common_options_visible():
    assert [parameter.id for parameter in NODE.parameters][-3:] == ["statistic", "strength", "offset"]
    controls = {component.bind.id: component for component in NODE.components if isinstance(component, (NumberField, Select, Slider))}
    assert isinstance(controls["statistic"], Select)
    assert not controls["statistic"].advanced
    assert isinstance(controls["strength"], Slider)
    assert not controls["strength"].advanced
    assert isinstance(controls["offset"], NumberField)
    assert controls["offset"].advanced
