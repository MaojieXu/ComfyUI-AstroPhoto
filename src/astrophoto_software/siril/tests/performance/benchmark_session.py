"""Measure complete, serial Siril driver calls with and without process reuse."""

import json
from statistics import median
from time import perf_counter

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.siril.adapter import driver, session


@pytest.mark.parametrize(("width", "height"), [(512, 512), (4000, 3875), (8000, 7750)])
def test_session_latency(tmp_path, width, height):
    executable = driver.detect()
    if executable is None:
        pytest.skip("Siril CLI unavailable")
    status, version = driver.validate(executable)
    assert status == "ready"
    source = tmp_path / "source.fits"
    pixels = np.random.default_rng(42).standard_normal((height, width), dtype=np.float32)
    pixels *= 0.008
    pixels += 0.1
    pixels[::97, ::101] = 0.9
    fits.writeto(source, pixels)
    del pixels

    def run(label):
        """Execute a command using the session under measurement."""
        target = tmp_path / f"{label}.fits"
        start = perf_counter()
        driver.SirilDriver(executable).autostretch(source, target, shadowsclip=-2.8, targetbg=0.25, linked=True, cancel=lambda: None)
        return (perf_counter() - start) * 1000

    timings = {"cold": [], "warm": []}
    try:
        for index in range(8):
            session.shutdown()
            cold = run("cold")
            warm = run("warm")
            session.shutdown()
            with fits.open(tmp_path / "cold.fits") as reference, fits.open(tmp_path / "warm.fits") as result:
                assert reference[0].data.shape == (height, width)
                assert result[0].data.dtype == reference[0].data.dtype
                assert np.array_equal(result[0].data, reference[0].data)
            for label, elapsed in (("cold", cold), ("warm", warm)):
                (tmp_path / f"{label}.fits").unlink()
                if index:
                    timings[label].append(round(elapsed, 2))
    finally:
        session.shutdown()
        source.unlink(missing_ok=True)
    medians = {key: median(values) for key, values in timings.items()}
    print(json.dumps({"size": [width, height], "version": version, "ms": timings, "median_ms": medians}))
