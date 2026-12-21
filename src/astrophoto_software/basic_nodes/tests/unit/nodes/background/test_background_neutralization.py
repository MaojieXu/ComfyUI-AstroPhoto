"""Check RGB background neutralization and its independent controls."""

import numpy as np
import pytest
from astrophoto.node_sdk import NumberField, RegionsSelector, Select, Slider, Toggle

from astrophoto_software.basic_nodes.nodes.background.background_neutralization import (
    AGGREGATE,
    EXTRA_COMPONENTS,
    EXTRA_PARAMETERS,
    NODE,
    SAMPLE_REGIONS,
    TARGET,
    aggregate_levels,
    neutralize,
    target_level,
)


def _rgb():
    plane = np.arange(16, dtype=np.float32).reshape(4, 4)
    return np.stack([plane, plane + 10.0, plane + 30.0])


def test_median_aggregate_moves_rgb_backgrounds_to_shared_median():
    levels = np.array([[10, 20, 100], [14, 28, 20], [12, 12, 60]], dtype=np.float64)
    pixels = np.stack([np.full((4, 4), value, dtype=np.float32) for value in (10, 20, 60)])
    result = neutralize(pixels, levels)
    np.testing.assert_allclose(result, [[[18.0] * 4] * 4, [[20.0] * 4] * 4, [[20.0] * 4] * 4])


@pytest.mark.parametrize(
    "statistic,target,custom,expected_levels,expected_target",
    [
        ("median", "median", 0.0, [6.0, 14.0, 50.0], 14.0),
        ("median", "mean", 0.0, [6.0, 14.0, 50.0], 70.0 / 3.0),
        ("median", "minimum", 0.0, [6.0, 14.0, 50.0], 6.0),
        ("median", "custom", 25.0, [6.0, 14.0, 50.0], 25.0),
        ("mean", "median", 0.0, [22.0, 14.0, 50.0], 22.0),
        ("mean", "mean", 0.0, [22.0, 14.0, 50.0], 86.0 / 3.0),
        ("mean", "minimum", 0.0, [22.0, 14.0, 50.0], 14.0),
        ("mean", "custom", -3.0, [22.0, 14.0, 50.0], -3.0),
    ],
)
def test_aggregate_target_strength_and_formula(statistic, target, custom, expected_levels, expected_target):
    levels = np.array([[0.0, 10.0, 30.0], [6.0, 14.0, 50.0], [60.0, 18.0, 70.0]], dtype=np.float64)
    pixels = _rgb()
    result = neutralize(pixels, levels, statistic, target, custom, strength=0.5)
    levels_array = np.asarray(expected_levels)
    expected = pixels - 0.5 * (levels_array - expected_target)[:, None, None]
    np.testing.assert_allclose(result, expected, atol=1e-5)
    np.testing.assert_allclose(aggregate_levels(levels, statistic), levels_array)
    assert target_level(levels_array, target, custom) == pytest.approx(expected_target)


def test_zero_strength_preserves_pixels_including_negatives():
    pixels = _rgb() - 20.0
    levels = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], dtype=np.float64)
    np.testing.assert_array_equal(neutralize(pixels, levels, strength=0.0), pixels)
    assert neutralize(pixels, levels, strength=0.0).min() < 0


def test_equal_weight_uses_rows_not_region_size():
    levels = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [30.0, 30.0, 30.0]], dtype=np.float64)
    np.testing.assert_allclose(aggregate_levels(levels, "mean"), [10.0, 10.0, 10.0])
    np.testing.assert_allclose(aggregate_levels(levels, "median"), [0.0, 0.0, 0.0])


def test_aggregate_uses_each_channels_valid_regions_independently():
    levels = np.array(
        [
            [10.0, 100.0, 1000.0],
            [30.0, 100.0, 5000.0],
            [np.nan, 400.0, 3000.0],
        ],
        dtype=np.float64,
    )
    np.testing.assert_allclose(aggregate_levels(levels, "median"), [20.0, 100.0, 3000.0])
    np.testing.assert_allclose(aggregate_levels(levels, "mean"), [20.0, 200.0, 3000.0])

    pixels = np.zeros((3, 2, 2), dtype=np.float32)
    result = neutralize(pixels, levels, strength=1.0)
    np.testing.assert_allclose(result[0], 80.0)
    np.testing.assert_allclose(result[1], 0.0)
    np.testing.assert_allclose(result[2], -2900.0)


@pytest.mark.parametrize("image", [np.zeros((4, 4), dtype=np.float32), np.zeros((4, 4, 4), dtype=np.float32)])
def test_neutralization_requires_rgb(image):
    with pytest.raises(ValueError, match="RGB image"):
        neutralize(image, np.ones((2, 3), dtype=np.float64))


@pytest.mark.parametrize(
    ("levels", "message"),
    [
        (np.zeros((0, 3), dtype=np.float64), "RGB sample levels"),
        (np.zeros((2, 1), dtype=np.float64), "RGB sample levels"),
        (np.array([[1.0, 2.0, np.nan]], dtype=np.float64), "finite"),
    ],
)
def test_invalid_region_levels_are_rejected(levels, message):
    with pytest.raises(ValueError, match=message):
        aggregate_levels(levels)


def test_invalid_neutralization_options_are_rejected():
    levels = np.ones((2, 3), dtype=np.float64)
    with pytest.raises(ValueError, match="aggregation"):
        aggregate_levels(levels, "mode")
    with pytest.raises(ValueError, match="target"):
        target_level(np.ones(3, dtype=np.float64), "maximum")
    with pytest.raises(ValueError, match="custom target"):
        target_level(np.ones(3, dtype=np.float64), "custom", np.nan)
    with pytest.raises(ValueError, match="strength"):
        neutralize(_rgb(), levels, strength=np.inf)


def test_node_configures_aggregation_independently_from_box_statistic():
    assert [parameter.id for parameter in NODE.parameters] == [
        "sample_regions",
        "aggregate",
        "target",
        "custom_target",
        "strength",
        "sample_statistic",
        "pixel_method",
        "sigma_low",
        "sigma_high",
        "pixel_iterations",
        "min_fraction",
        "pixel_channel_mode",
        "quality_channel_mode",
        "dispersion_rejection",
        "dispersion_sigma",
        "auto_filter",
    ]
    assert AGGREGATE.id == "aggregate"
    assert AGGREGATE is not next(parameter for parameter in NODE.parameters if parameter.id == "sample_statistic")
    controls = {component.bind.id: component for component in NODE.components if hasattr(component, "bind")}
    assert isinstance(controls["sample_regions"], RegionsSelector)
    assert SAMPLE_REGIONS.geometry == "regions"
    assert isinstance(controls["aggregate"], Select)
    assert isinstance(controls["target"], Select)
    assert isinstance(controls["custom_target"], NumberField)
    assert controls["custom_target"].visible_when == (TARGET, ("custom",))
    assert isinstance(controls["strength"], Slider)
    assert controls["pixel_iterations"].advanced
    assert controls["min_fraction"].advanced
    assert [component.bind.id for component in EXTRA_COMPONENTS] == [
        "pixel_channel_mode",
        "quality_channel_mode",
        "dispersion_rejection",
        "dispersion_sigma",
    ]
    assert [parameter.id for parameter in EXTRA_PARAMETERS] == [component.bind.id for component in EXTRA_COMPONENTS]
    assert isinstance(controls["pixel_channel_mode"], Select)
    assert isinstance(controls["quality_channel_mode"], Select)
    assert isinstance(controls["dispersion_rejection"], Toggle)
    assert isinstance(controls["dispersion_sigma"], Slider)
    assert controls["pixel_channel_mode"].bind.default == "linked"
    assert controls["quality_channel_mode"].bind.default == "linked"
    assert controls["dispersion_rejection"].bind.default is False
    assert controls["dispersion_sigma"].bind.default == 3.0
    assert [port.id for port in NODE.outputs] == ["result"]
    assert NODE.execution is not None and NODE.execution.require_same_size
