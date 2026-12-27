"""Check timing and pixel comparison helpers without measuring performance."""

from unittest.mock import Mock

import numpy
import pytest

from . import measure_median_ms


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
