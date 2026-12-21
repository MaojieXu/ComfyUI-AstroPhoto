"""Opt-in small CPU benchmark for range discovery and the Gamma transfer."""

import tracemalloc
from statistics import median
from time import perf_counter

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.stretch.gamma_stretch import process
from astrophoto_software.basic_nodes.normalization import resolve_range


@pytest.mark.parametrize("mode", ["declared", "input", "minmax", "percentile"])
def test_gamma_ranges(mode):
    pixels = np.linspace(1000, 60000, 1024 * 1024, dtype=np.float32).reshape(1024, 1024)
    known = (1000.0, 60000.0) if mode == "declared" else None

    def render():
        bounds = resolve_range(pixels, known, "input" if known else mode)
        return process(pixels, 2.2, input_range=bounds)

    baseline = render()
    assert baseline.dtype == np.float32 and baseline.min() == 0 and baseline.max() == 1
    durations = []
    for _ in range(7):
        start = perf_counter()
        output = render()
        durations.append((perf_counter() - start) * 1000)
        np.testing.assert_array_equal(output, baseline)
    tracemalloc.start()
    try:
        render()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    print(f"{mode}: median {median(durations):.2f} ms, traced peak {peak / 2**20:.2f} MiB")
