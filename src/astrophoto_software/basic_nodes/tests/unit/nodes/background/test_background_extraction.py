"""Check per-region background fitting, correction, and node declarations."""

import numpy as np
import pytest
from astrophoto.node_sdk import NumberField, RegionsSelector, Select, Slider, Toggle

from astrophoto_software.basic_nodes.nodes.background.background_extraction import (
    CORRECTION,
    IMAGE,
    NODE,
    PRESERVE_BACKGROUND,
    SAMPLE_REGIONS,
    _fit_background,
    correct_background,
    extract,
    fit_background,
)


def _sky_sample(degree):
    y, x = np.mgrid[-1:1:64j, -1:1:64j]
    sky = 0.2 + 0.02 * x - 0.03 * y
    smooth = sky + 0.002 * np.linspace(-1, 1, 64) ** degree
    model = np.stack([smooth, smooth + 0.2, smooth * 2])
    image = model.copy()
    image[:, 30, 30] += 0.5
    return image.astype(np.float32), model.astype(np.float32)


def _samples(model):
    grid = np.linspace(4, 59, 6).round().astype(int)
    centers = np.array([(float(x), float(y)) for y in grid for x in grid], dtype=np.float64)
    if model.ndim == 2:
        levels = np.array([[model[int(y), int(x)]] for x, y in centers], dtype=np.float64)
    else:
        levels = np.stack([model[:, int(y), int(x)] for x, y in centers]).astype(np.float64)
    return centers, levels


def _assert_subtraction(result, background, image, model, strength, preserve, offset=0.0):
    np.testing.assert_allclose(background, model, atol=1e-4)
    adjustment = model - np.median(model, axis=(-2, -1), keepdims=True) if preserve else model
    np.testing.assert_allclose(result, image - strength * adjustment + offset, atol=1e-4)


@pytest.mark.parametrize("degree", [1, 2, 3])
@pytest.mark.parametrize("strength", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("preserve", [False, True])
def test_sky_model(degree, strength, preserve):
    image, model = _sky_sample(degree)
    centers, levels = _samples(model)
    result, background = extract(image, centers, levels, degree, 2.5, strength, preserve)
    _assert_subtraction(result, background, image, model, strength, preserve)


@pytest.mark.parametrize("preserve", [False, True])
@pytest.mark.parametrize("strength", [0.0, 0.5, 1.0])
def test_division_matches_normalized_median_model(preserve, strength):
    image, model = _sky_sample(2)
    centers, levels = _samples(model)
    result, background = extract(
        image,
        centers,
        levels,
        degree=2,
        rejection_sigma=2.5,
        strength=strength,
        preserve_background=preserve,
        correction="division",
        offset=0.25,
    )
    np.testing.assert_allclose(background, model, atol=1e-4)
    level = np.median(background, axis=(-2, -1), keepdims=True)
    expected = image * ((1.0 - strength) + strength * level / background) + 0.25
    np.testing.assert_allclose(result, expected, atol=1e-4)


def test_division_accepts_tiny_positive_constant_model():
    model = np.full((4, 4), 1e-9, dtype=np.float32)
    image = np.full((4, 4), 2e-9, dtype=np.float32)
    result = correct_background(image, model, correction="division")
    np.testing.assert_allclose(result, image)


@pytest.mark.parametrize(
    "background",
    [
        np.zeros((4, 4), dtype=np.float32),
        np.full((4, 4), -1.0, dtype=np.float32),
        np.full((4, 4), 1.0, dtype=np.float32) * np.array([[1.0, np.finfo(np.float32).eps / 4] * 2] * 4, dtype=np.float32),
        np.full((4, 4), np.nan, dtype=np.float32),
    ],
)
def test_division_rejects_tiny_or_non_positive_model(background):
    with pytest.raises(ValueError, match="positive background model"):
        correct_background(np.ones((4, 4), dtype=np.float32), background, correction="division")


def test_subtraction_offset_preserves_negative_values():
    model = np.arange(16, dtype=np.float32).reshape(4, 4)
    image = np.linspace(-8.0, 0.0, 16, dtype=np.float32).reshape(4, 4)
    preserved = correct_background(image, model, strength=0.5, preserve_background=True, offset=0.25)
    expected = image - 0.5 * (model - np.median(model)) + 0.25
    np.testing.assert_allclose(preserved, expected, atol=1e-5)
    assert preserved.min() < 0
    full = correct_background(image, model, strength=1.0, preserve_background=False, offset=0.0)
    np.testing.assert_allclose(full, image - model, atol=1e-5)


@pytest.mark.parametrize("degree,minimum", [(1, 3), (2, 6), (3, 10)])
def test_insufficient_independent_samples_are_rejected(degree, minimum):
    centers = np.array([(float(x), 10.0) for x in range(minimum - 1)], dtype=np.float64)
    levels = np.ones((len(centers), 1), dtype=np.float64)
    with pytest.raises(ValueError, match=f"{minimum} independent"):
        fit_background(np.zeros((32, 32), dtype=np.float32), centers, levels, degree, 2.5)


def test_fit_rejects_outlier_region():
    y, x = np.mgrid[-1:1:64j, -1:1:64j]
    sky = (0.2 + 0.03 * x - 0.02 * y).astype(np.float64)
    image = sky.astype(np.float32)
    centers, levels = _samples(sky)
    levels += np.random.default_rng(7).normal(0, 0.002, levels.shape)
    outlier = len(centers) // 2
    levels[outlier] += 5.0
    filtered = fit_background(image, centers, levels, 1, 2.5, rejection_iterations=3)
    unfiltered = fit_background(image, centers, levels, 1, 2.5, rejection_iterations=0)
    x0, y0 = (int(round(value)) for value in centers[outlier])
    assert abs(filtered[y0, x0] - sky[y0, x0]) < abs(unfiltered[y0, x0] - sky[y0, x0]) * 0.5


def test_fit_ignores_non_finite_region_levels():
    model = np.full((16, 16), 3.0, dtype=np.float32)
    centers = np.array([(x, y) for y in (2.0, 8.0, 13.0) for x in (2.0, 8.0, 13.0)], dtype=np.float64)
    levels = np.full((len(centers), 1), 3.0, dtype=np.float64)
    levels[4] = np.nan
    fitted = fit_background(model, centers, levels, 1, 2.5)
    np.testing.assert_allclose(fitted, 3.0, atol=1e-5)


def test_mismatched_measurement_channels_are_rejected():
    image = np.zeros((3, 8, 8), dtype=np.float32)
    centers = np.array([(1.0, 1.0), (4.0, 1.0), (1.0, 4.0)], dtype=np.float64)
    with pytest.raises(ValueError, match="do not match image channels"):
        fit_background(image, centers, np.ones((3, 1), dtype=np.float64), 1, 2.5)


def test_node_declares_regions_sampling_and_controls():
    assert [parameter.id for parameter in NODE.parameters] == [
        "sample_regions",
        "grid_size",
        "sample_statistic",
        "pixel_method",
        "sigma_low",
        "sigma_high",
        "pixel_iterations",
        "min_fraction",
        "correction",
        "degree",
        "rejection_sigma",
        "rejection_iterations",
        "strength",
        "preserve_background",
        "offset",
        "pixel_channel_mode", "quality_channel_mode", "dispersion_rejection", "dispersion_sigma",
        "model_channel_mode", "model_rejection", "auto_filter",
    ]
    controls = {component.bind.id: component for component in NODE.components if hasattr(component, "bind")}
    assert isinstance(controls["sample_regions"], RegionsSelector)
    assert SAMPLE_REGIONS.geometry == "regions"
    assert SAMPLE_REGIONS.relative_to is IMAGE
    assert isinstance(controls["sample_statistic"], Select)
    assert not controls["sample_statistic"].advanced
    assert controls["pixel_iterations"].advanced
    assert controls["min_fraction"].advanced
    assert isinstance(controls["correction"], Select)
    assert isinstance(controls["preserve_background"], Toggle)
    assert controls["preserve_background"].visible_when == (CORRECTION, ("subtract",))
    assert isinstance(controls["rejection_iterations"], Slider)
    assert controls["rejection_iterations"].advanced
    assert isinstance(controls["offset"], NumberField)
    assert controls["offset"].advanced
    assert PRESERVE_BACKGROUND.default is True
    assert [port.id for port in NODE.outputs] == ["result", "background"]


@pytest.mark.parametrize("mode", ["linked", "independent"])
def test_rank_loss_keeps_the_last_solved_mask(mode):
    image = np.zeros((3, 16, 16), dtype=np.float32)
    centers = np.array([(1, 1), (1, 8), (1, 12), (1, 14), (10, 4), (10, 8)])
    levels = np.ones((6, 3))
    levels[:, 2] += [0, 0.1, -0.1, 0, 30, -30]
    result = _fit_background(image, centers, levels, 1, 1.0, 3, mode)
    assert result.limited.any()
    assert result.accepted.all()
    np.testing.assert_array_equal(result.background, fit_background(image, centers, levels, 1, 1.0, model_rejection=False))
