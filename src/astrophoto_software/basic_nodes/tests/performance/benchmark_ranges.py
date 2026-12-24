"""Opt-in small CPU benchmark for the unclipped Gamma transfer."""

import tracemalloc
from statistics import median
from time import perf_counter

import numpy as np

from astrophoto_software.basic_nodes.nodes.stretch.gamma_stretch import process


def test_gamma_ranges():
    """Measure gamma correction across the declared sample ranges."""
    pixels = np.linspace(0, 1, 1024 * 1024, dtype=np.float32).reshape(1024, 1024)

    def render():
        """Render the selected range using the current gamma setting."""
        return process(pixels, 2.2)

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
    print(f"Gamma: median {median(durations):.2f} ms, traced peak {peak / 2**20:.2f} MiB")
