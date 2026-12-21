"""Opt-in small CPU benchmark for shared region background statistics."""

from statistics import median
from time import perf_counter

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.background.samples import measure_region

REGIONS = 144
SIZE = 32


@pytest.mark.parametrize("channels", [1, 3])
@pytest.mark.parametrize("method", ["none", "mad", "sigma", "percentile"])
def test_measure_regions(channels, method):
    background = np.arange(1, channels + 1, dtype=np.float32) * 100.0
    regions = np.empty((REGIONS, channels, SIZE, SIZE), dtype=np.float32)
    regions[:] = background.reshape(1, channels, 1, 1)
    regions[:, :, 7, 11] += 500.0
    inputs = regions[:, 0] if channels == 1 else regions
    expected_count = SIZE * SIZE if method == "none" else SIZE * SIZE - 1

    def run():
        return [measure_region(inputs[index], method=method) for index in range(REGIONS)]

    baseline = run()
    for stats, count in baseline:
        assert stats.shape == (channels,)
        np.testing.assert_array_equal(stats, background.astype(np.float64))
        assert count == expected_count

    durations = []
    for _ in range(5):
        start = perf_counter()
        outputs = run()
        durations.append((perf_counter() - start) * 1000.0)
        for stats, count in outputs:
            np.testing.assert_array_equal(stats, background.astype(np.float64))
            assert count == expected_count
    print(f"channels={channels} method={method}: median {median(durations):.2f} ms for {REGIONS}x{SIZE}x{SIZE} regions")
