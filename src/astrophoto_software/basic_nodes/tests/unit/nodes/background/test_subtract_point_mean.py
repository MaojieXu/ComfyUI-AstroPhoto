"""Check per-channel point means and display-coordinate selection."""

import numpy as np
import pytest
from astrophoto.node_sdk import NumberField, Select, Slider

from astrophoto_software.basic_nodes.nodes.background.subtract_point_mean import NODE, process


def test_subtract_points_uses_a_separate_level_per_channel():
    rgb = np.arange(36, dtype=np.float32).reshape(3, 3, 4)
    result = process(rgb, [(1, 0), (3, 2)])
    levels = np.array([rgb[channel, 0, 1] + rgb[channel, 2, 3] for channel in range(3)]) / 2
    expected = rgb - levels[:, None, None]
    np.testing.assert_array_equal(result, expected)


def test_subtract_points_requires_a_sample():
    with pytest.raises(ValueError, match="sample point"):
        process(np.zeros((3, 4), dtype=np.float32), ())


def test_subtract_points_uses_median_strength_and_offset():
    pixels = np.array([[-5.0, 0.0, 1.0, 2.0], [3.0, 4.0, 5.0, 6.0], [20.0, 7.0, 8.0, 9.0]], dtype=np.float32)
    points = ((0, 0), (1, 0), (2, 0))
    median_result = process(pixels, points, statistic="median", strength=0.5, offset=-0.25)
    np.testing.assert_allclose(median_result, pixels - 0.25)
    mean_result = process(pixels, points, statistic="mean", strength=0.5, offset=-0.25)
    np.testing.assert_allclose(mean_result, pixels + 2 / 3 - 0.25)
    assert median_result.min() < 0


def test_new_point_controls_keep_common_options_visible():
    assert [parameter.id for parameter in NODE.parameters][-3:] == ["statistic", "strength", "offset"]
    controls = {component.bind.id: component for component in NODE.components if isinstance(component, (NumberField, Select, Slider))}
    assert isinstance(controls["statistic"], Select)
    assert not controls["statistic"].advanced
    assert isinstance(controls["strength"], Slider)
    assert not controls["strength"].advanced
    assert isinstance(controls["offset"], NumberField)
    assert controls["offset"].advanced
