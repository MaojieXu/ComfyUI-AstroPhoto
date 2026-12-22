"""Check stretch execution wiring, NaN propagation, and Bayer rejection."""

from pathlib import Path

import numpy as np
import pytest
from astropy.io.fits import Header

from astrophoto_software.basic_nodes.nodes.stretch import (
    asinh_stretch,
    auto_stretch,
    gamma_stretch,
    linear_stretch,
    log_stretch,
)


class _Environment:
    def __init__(self, pixels, header=None):
        self.pixels = np.asarray(pixels, dtype=np.float32)
        self.header = Header() if header is None else Header(header)
        self.result = None

    def load(self, path):
        return self.pixels.copy(), self.header.copy()

    def save(self, result, header, destination):
        self.result = result


class _Context:
    def __init__(self, module, pixels, *, header=None, **overrides):
        self.values = {parameter: overrides.get(parameter.id, parameter.default) for parameter in module.NODE.parameters}
        self.values[module.IMAGE] = Path("input.fits")
        self.env = _Environment(pixels, header)

    def __getitem__(self, field):
        return self.values[field]

    def output_path(self, port, index=0):
        return Path("output.fits")


def _run(module, pixels, *, header=None, **overrides):
    ctx = _Context(module, pixels, header=header, **overrides)
    module.execute(ctx)
    return ctx.env.result


@pytest.mark.parametrize(
    ("module", "overrides", "expected"),
    [
        (
            linear_stretch,
            {"black": 0.25, "white": 2.0},
            lambda pixels: (pixels.astype(np.float64) - 0.25) / 1.75,
        ),
        (
            asinh_stretch,
            {"strength": 10.0},
            lambda pixels: np.arcsinh(10.0 * pixels.astype(np.float64)) / np.arcsinh(10.0),
        ),
        (
            gamma_stretch,
            {"gamma": 4.0},
            lambda pixels: np.power(pixels.astype(np.float64), 0.25),
        ),
        (
            log_stretch,
            {"strength": 4.0},
            lambda pixels: np.log1p(4.0 * pixels.astype(np.float64)) / np.log(5.0),
        ),
    ],
)
def test_manual_execute_preserves_nan_without_clipping(module, overrides, expected):
    pixels = np.array([np.nan, 0.25, 2.0], dtype=np.float32)
    actual = _run(module, pixels, **overrides)
    assert np.isnan(actual[0])
    np.testing.assert_allclose(actual[1:], expected(pixels[1:]), atol=1e-6)


@pytest.mark.parametrize(
    "module",
    [linear_stretch, asinh_stretch, gamma_stretch, log_stretch, auto_stretch],
)
def test_execute_rejects_a_bayer_mosaic(module):
    with pytest.raises(ValueError, match="Bayer"):
        _run(module, np.array([0.25, 2.0], dtype=np.float32), header=Header({"BAYERPAT": "RGGB"}))


def test_auto_execute_writes_the_processed_image():
    pixels = np.array([[-2.0, 0.0, np.nan, 8.0, 2.0]], dtype=np.float32)
    actual = _run(auto_stretch, pixels)
    np.testing.assert_array_equal(actual, auto_stretch.process(pixels))
