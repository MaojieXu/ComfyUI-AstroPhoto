"""Opt-in CPU timings through execute_node including FITS I/O and result publication."""

from statistics import median
from time import perf_counter

import numpy as np
import pytest


@pytest.mark.parametrize("channels", [1, 3])
def test_calibration_and_background(runner, channels):
    y, x = np.indices((512, 512), dtype=np.float32)
    plane = 100 + x / 4 + y / 8
    sky = plane if channels == 1 else np.stack([plane, plane + 10, plane + 20])
    times = []
    for step in range(6):
        offset = float(step % 2)
        sources = runner.publish({"image": sky + 10 + offset, "master_dark": np.full_like(sky, 10)})
        start = perf_counter()
        light = runner.run("AstroPhotoImageCalibrationV2", sources)
        calibrated = perf_counter()
        args = {"image": light.refs[0]}
        node = "AstroPhotoBackgroundExtractionV2"
        result = runner.run(node, args)
        fitted = perf_counter()
        hit = runner.run(node, args)
        end = perf_counter()
        assert hit.refs == result.refs
        corrected, model = (runner.read(ref, formal=True)[0] for ref in result.refs)
        np.testing.assert_allclose(corrected + model, sky + offset, atol=1e-4)
        if step:
            times.append((calibrated - start, fitted - calibrated, end - fitted))
    for name, durations in zip(("calibration", "background", "cache_hit"), zip(*times, strict=True), strict=True):
        print(f"{channels=} {name}: {median(durations) * 1000:.3f} ms")
