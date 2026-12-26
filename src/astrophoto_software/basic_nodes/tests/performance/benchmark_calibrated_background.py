"""Opt-in node timings including FITS I/O and result publication."""

from statistics import median
from time import perf_counter

import numpy
import pytest

_MEASURED_ITERATION_COUNT = 5
_SKY_IMAGE_SIDE_PIXELS = 512


@pytest.mark.parametrize("input_channel_count", [1, 3])
def test_calibration_background_cache_flow_timings(
    registered_node_runner, input_channel_count
):
    """Measure calibration, background extraction, and cache-hit node execution."""
    pixel_row_indices, pixel_column_indices = numpy.indices(
        (_SKY_IMAGE_SIDE_PIXELS, _SKY_IMAGE_SIDE_PIXELS), dtype=numpy.float32
    )
    base_sky_plane = 100 + pixel_column_indices / 4 + pixel_row_indices / 8
    synthetic_sky_pixels = (
        base_sky_plane
        if input_channel_count == 1
        else numpy.stack(
            [base_sky_plane, base_sky_plane + 10, base_sky_plane + 20]
        )
    )
    stage_timings_seconds = []
    for calibration_iteration_index in range(_MEASURED_ITERATION_COUNT + 1):
        iteration_timings_seconds = run_calibrated_background_pass(
            registered_node_runner, synthetic_sky_pixels, float(calibration_iteration_index % 2)
        )
        if calibration_iteration_index:
            stage_timings_seconds.append(iteration_timings_seconds)
    for timing_stage_name, stage_duration_sample_seconds in zip(
        ("calibration", "background", "cache_hit"),
        zip(*stage_timings_seconds, strict=True),
        strict=True,
    ):
        print(
            f"channels={input_channel_count} {timing_stage_name}: "
            f"{median(stage_duration_sample_seconds) * 1000:.3f} ms"
        )


def run_calibrated_background_pass(
    registered_node_runner, synthetic_sky_pixels: numpy.ndarray, sky_offset_adu: float
) -> tuple[float, float, float]:
    """Publish a synthetic light and dark, calibrate and verify both background outputs.

    Args:
        registered_node_runner: Registered nodes and isolated canvas cache.
        synthetic_sky_pixels: Grayscale or RGB samples before adding dark current.
        sky_offset_adu: Alternating sky pedestal in detector units.

    Returns:
        Calibration, extraction and cached lookup times in seconds, excluding verification.
    """
    published_input_references = registered_node_runner.publish_fixture_images(
        {
            "image": synthetic_sky_pixels + 10 + sky_offset_adu,
            "master_dark": numpy.full_like(synthetic_sky_pixels, 10),
        }
    )
    calibration_start_seconds = perf_counter()
    calibration_execution_result = registered_node_runner.run_registered_node(
        "AstroPhotoImageCalibrationV2", published_input_references
    )
    calibration_end_seconds = perf_counter()
    background_node_arguments = {"image": calibration_execution_result.execution_result_references[0]}
    background_node_type = "AstroPhotoBackgroundExtractionV2"
    background_execution_result = registered_node_runner.run_registered_node(background_node_type, background_node_arguments)
    background_end_seconds = perf_counter()
    cache_hit_result = registered_node_runner.run_registered_node(background_node_type, background_node_arguments)
    cache_hit_end_seconds = perf_counter()
    background_output_references = background_execution_result.execution_result_references
    assert cache_hit_result.execution_result_references == background_output_references
    corrected_image_pixels, estimated_background_pixels = (
        registered_node_runner.read_published_pixels(published_result_reference)
        for published_result_reference in background_output_references
    )
    numpy.testing.assert_allclose(
        corrected_image_pixels + estimated_background_pixels, synthetic_sky_pixels + sky_offset_adu, atol=1e-4
    )
    return (
        calibration_end_seconds - calibration_start_seconds,
        background_end_seconds - calibration_end_seconds,
        cache_hit_end_seconds - background_end_seconds,
    )
