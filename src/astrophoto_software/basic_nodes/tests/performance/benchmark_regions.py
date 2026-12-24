"""Opt-in small CPU benchmark for shared region background statistics."""

from statistics import median
from time import perf_counter

import numpy as np

from astrophoto_software.basic_nodes.nodes.background.background_neutralization import process

REGIONS = 144
SIZE = 32


def test_measure_regions():
    """Benchmark region measurement on the chosen image fixture."""
    background = np.array([100, 200, 300], dtype="f4")
    image = np.broadcast_to(background[:, None, None], (3, SIZE, SIZE)).copy()
    image[:, 7, 11] += 500.0

    def run():
        """Measure the prepared sampling regions."""
        return [process(image, (0, 0, SIZE, SIZE)) for _ in range(REGIONS)]

    baseline = run()
    np.testing.assert_array_equal(baseline[0][:, 0, 0], [200, 200, 200])

    durations = []
    for _ in range(5):
        start = perf_counter()
        outputs = run()
        durations.append((perf_counter() - start) * 1000.0)
        np.testing.assert_array_equal(outputs, baseline)
    print(f"median {median(durations):.2f} ms for {REGIONS}x{SIZE}x{SIZE} RGB regions")
