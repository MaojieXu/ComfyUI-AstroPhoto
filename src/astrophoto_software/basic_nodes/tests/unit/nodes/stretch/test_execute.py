"""Check stretch execute wiring for resolved ranges and Asinh RGB modes."""

from pathlib import Path

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.stretch import asinh_stretch, gamma_stretch, linear_stretch, log_stretch


class _Environment:
    def __init__(self, pixels):
        self.pixels = np.asarray(pixels, dtype=np.float32)
        self.result = None

    def load(self, path):
        return self.pixels.copy(), object()

    def save(self, result, header, destination):
        self.result = result


class _Context:
    def __init__(self, module, pixels, *, input_range=None, **overrides):
        self.values = {parameter: overrides.get(parameter.id, parameter.default) for parameter in module.NODE.parameters}
        self.values[module.IMAGE] = Path("input.fits")
        self.input_ranges = {} if input_range is None else {module.IMAGE: input_range}
        self.range_sources = {}
        self.env = _Environment(pixels)

    def __getitem__(self, field):
        return self.values[field]

    def output_path(self, port, index=0):
        return Path("output.fits")


def _run(module, pixels, *, input_range=None, **overrides):
    ctx = _Context(module, pixels, input_range=input_range, **overrides)
    module.execute(ctx)
    return ctx.env.result


def test_linear_execute_resolves_auto_ranges_and_keeps_manual_physical_bounds():
    pixels = np.array([-100.0, 1000.0, 5000.0, 9000.0, 10000.0], dtype=np.float32)
    automatic = _run(linear_stretch, pixels, input_range=(0.0, 10000.0))
    np.testing.assert_allclose(automatic, np.clip(pixels / 10000.0, 0.0, 1.0), atol=1e-6)

    adjusted = _run(
        linear_stretch,
        pixels,
        input_range=(0.0, 10000.0),
        black=0.1,
        white=0.9,
    )
    expected = np.clip((pixels / 10000.0 - 0.1) / 0.8, 0.0, 1.0)
    np.testing.assert_allclose(adjusted, expected, atol=1e-6)

    manual = _run(linear_stretch, pixels, range_mode="manual", black=1000.0, white=9000.0)
    np.testing.assert_allclose(manual, np.clip((pixels - 1000.0) / 8000.0, 0.0, 1.0), atol=1e-6)

    minmax = _run(linear_stretch, pixels, range_mode="minmax")
    np.testing.assert_allclose(minmax, np.clip((pixels + 100.0) / 10100.0, 0.0, 1.0), atol=1e-6)


@pytest.mark.parametrize(
    ("module", "primary"),
    [
        (gamma_stretch, 2.2),
        (log_stretch, 10.0),
        (asinh_stretch, 10.0),
    ],
)
def test_stretch_execute_passes_resolved_range_to_process(module, primary):
    pixels = np.array([0.0, 25.0, 50.0, 100.0], dtype=np.float32)
    actual = _run(module, pixels, range_mode="minmax")
    expected = module.process(pixels, primary, input_range=(0.0, 100.0))
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_stretch_execute_uses_manual_bounds():
    pixels = np.array([0.0, 10.0, 50.0, 90.0, 100.0], dtype=np.float32)
    actual = _run(gamma_stretch, pixels, range_mode="manual", manual_low=10.0, manual_high=90.0)
    expected = gamma_stretch.process(pixels, 2.2, input_range=(10.0, 90.0))
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_asinh_rgb_default_is_shared_and_can_resolve_channels_independently():
    pixels = np.array(
        [
            [[0.0, 10.0, 20.0]],
            [[100.0, 150.0, 200.0]],
            [[-5.0, 0.0, 5.0]],
        ],
        dtype=np.float32,
    )
    shared = _run(asinh_stretch, pixels, range_mode="minmax")
    expected_shared = asinh_stretch.process(pixels, 10.0, input_range=(-5.0, 200.0))
    np.testing.assert_allclose(shared, expected_shared, atol=1e-6)

    independent = _run(asinh_stretch, pixels, range_mode="minmax", linked_range=False)
    expected_independent = np.stack(
        [
            asinh_stretch.process(
                pixels[channel],
                10.0,
                input_range=(float(pixels[channel].min()), float(pixels[channel].max())),
            )
            for channel in range(3)
        ],
        axis=0,
    )
    np.testing.assert_allclose(independent, expected_independent, atol=1e-6)
    assert not np.allclose(shared, independent)
    assert shared[0, 0, -1] < independent[0, 0, -1]


def test_asinh_luminance_mode_scales_rgb_channels_from_stretched_luminance():
    pixels = np.stack(
        [
            np.array([[0.05, 0.08], [0.06, 0.09]], dtype=np.float32),
            np.array([[0.10, 0.12], [0.11, 0.14]], dtype=np.float32),
            np.array([[0.15, 0.20], [0.18, 0.22]], dtype=np.float32),
        ],
        axis=0,
    )
    luminance = pixels[0] * 0.2126 + pixels[1] * 0.7152 + pixels[2] * 0.0722
    stretched = asinh_stretch.process(luminance, 10.0, input_range=(0.0, 1.0))
    expected = np.clip(pixels * (stretched / luminance), 0.0, 1.0)

    actual = _run(
        asinh_stretch,
        pixels,
        input_range=(0.0, 1.0),
        luminance_mode=True,
    )
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    np.testing.assert_allclose(actual[1] / actual[0], pixels[1] / pixels[0], rtol=1e-5)
    weighted = actual[0] * 0.2126 + actual[1] * 0.7152 + actual[2] * 0.0722
    np.testing.assert_allclose(weighted, stretched, atol=1e-5)

    rgb_mode = _run(asinh_stretch, pixels, input_range=(0.0, 1.0))
    assert not np.allclose(actual, rgb_mode)
