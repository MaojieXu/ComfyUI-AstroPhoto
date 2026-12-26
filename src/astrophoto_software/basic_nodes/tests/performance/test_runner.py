"""Check isolated benchmark wiring on tiny FITS images without measuring performance."""

from unittest.mock import Mock

import numpy
import pytest

from . import benchmark_calibrated_background, measure_median_ms


def test_median_uses_milliseconds_and_checks_each_result(monkeypatch):
    """Verify unit conversion, sample selection and pixel mismatch detection without timing real work."""
    synthetic_clock_mock = Mock(side_effect=[0, 0.5, 1, 1.25, 2, 3, 4, 5])
    monkeypatch.setattr(__package__ + ".perf_counter", synthetic_clock_mock)
    expected_region_pixels = [numpy.array([[1, 2]])]
    image_operation_mock = Mock(return_value=expected_region_pixels)
    assert measure_median_ms(image_operation_mock, expected_region_pixels, timed_iteration_count=3) == 500
    assert image_operation_mock.call_count == 3
    with pytest.raises(AssertionError, match="not equal"):
        measure_median_ms(image_operation_mock, [numpy.array([[2, 1]])], timed_iteration_count=1)


@pytest.mark.parametrize("input_channel_count", [1, 3])
def test_calibrated_background_pass_reads_both_outputs_and_reuses_publication(
    registered_node_runner, input_channel_count, monkeypatch
):
    """Use a synthetic clock to check stage order and the real published output references."""
    source_sky_pixels = numpy.arange(256, dtype=numpy.float32).reshape(16, 16)
    if input_channel_count == 3:
        source_sky_pixels = numpy.stack([source_sky_pixels, source_sky_pixels + 10, source_sky_pixels + 20])
    monkeypatch.setattr(benchmark_calibrated_background, "perf_counter", Mock(side_effect=[0, 3, 5, 6]))
    stage_timings_seconds = benchmark_calibrated_background.run_calibrated_background_pass(
        registered_node_runner, source_sky_pixels, 1.0
    )
    assert stage_timings_seconds == (3, 2, 1)
