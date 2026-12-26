"""Measure complete, serial Siril driver calls with and without process reuse."""

import json
from statistics import median
from time import perf_counter

import numpy
import pytest
from astropy.io import fits

from astrophoto_software.siril.adapter import driver, session

WARMUP_PAIR_COUNT = 1
MEASURED_PAIR_COUNT = 7


@pytest.mark.parametrize(
    ("image_width_pixels", "image_height_pixels"),
    [(512, 512), (4000, 3875), (8000, 7750)],
)
def test_siril_session_latency(tmp_path, image_width_pixels, image_height_pixels):
    """Measure cold and warm autostretch calls for several image sizes."""
    siril_executable_path = driver.detect_siril_executable()
    if siril_executable_path is None:
        pytest.skip("Siril CLI unavailable")
    validation_status_name, reported_version_text = (
        driver.validate_siril_executable(siril_executable_path)
    )
    assert validation_status_name == "ready"
    source_image_path = tmp_path / "source.fits"
    synthetic_image_pixels = numpy.random.default_rng(42).standard_normal(
        (image_height_pixels, image_width_pixels), dtype=numpy.float32
    )
    synthetic_image_pixels *= 0.008
    synthetic_image_pixels += 0.1
    synthetic_image_pixels[::97, ::101] = 0.9
    fits.writeto(source_image_path, synthetic_image_pixels)
    del synthetic_image_pixels

    def run_autostretch_timing(timing_label_name):
        """Execute one timed autostretch call using the session under measurement.

        Args:
            timing_label_name: Timing bucket name used for the destination file name.

        Returns:
            Elapsed wall-clock duration in milliseconds.
        """
        target_image_path = tmp_path / f"{timing_label_name}.fits"
        start_time_seconds = perf_counter()
        driver.SirilCommandDriver(
            siril_executable_path
        ).run_autostretch_operation(
            source_image_path,
            target_image_path,
            shadows_clipping_value=-2.8,
            target_background_value=0.25,
            is_linked_channels=True,
            operation_cancellation_callback=lambda: None,
        )
        return (perf_counter() - start_time_seconds) * 1000

    durations_ms_by_session_state = {"cold": [], "warm": []}
    try:
        for timing_pair_index in range(WARMUP_PAIR_COUNT + MEASURED_PAIR_COUNT):
            session.shutdown_siril_session()
            cold_elapsed_ms = run_autostretch_timing("cold")
            warm_elapsed_ms = run_autostretch_timing("warm")
            session.shutdown_siril_session()
            with fits.open(
                tmp_path / "cold.fits"
            ) as reference_fits_hdus, fits.open(
                tmp_path / "warm.fits"
            ) as result_fits_hdus:
                assert reference_fits_hdus[0].data.shape == (
                    image_height_pixels,
                    image_width_pixels,
                )
                assert (
                    result_fits_hdus[0].data.dtype
                    == reference_fits_hdus[0].data.dtype
                )
                assert numpy.array_equal(
                    result_fits_hdus[0].data, reference_fits_hdus[0].data
                )
            for timing_label_name, measured_elapsed_ms in (
                ("cold", cold_elapsed_ms),
                ("warm", warm_elapsed_ms),
            ):
                (tmp_path / f"{timing_label_name}.fits").unlink()
                if timing_pair_index >= WARMUP_PAIR_COUNT:
                    durations_ms_by_session_state[timing_label_name].append(
                        round(measured_elapsed_ms, 2)
                    )
    finally:
        session.shutdown_siril_session()
        source_image_path.unlink(missing_ok=True)
    medians_ms_by_session_state = {
        session_state_name: median(measured_durations_ms)
        for session_state_name, measured_durations_ms in durations_ms_by_session_state.items()
    }
    print(
        json.dumps(
            {
                "size": [image_width_pixels, image_height_pixels],
                "version": reported_version_text,
                "ms": durations_ms_by_session_state,
                "median_ms": medians_ms_by_session_state,
            }
        )
    )
