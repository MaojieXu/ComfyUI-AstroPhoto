"""Opt-in CPU timings through execute_node including FITS I/O and result publication."""

from statistics import median
from time import perf_counter

import numpy
import pytest


@pytest.mark.parametrize("input_channel_count", [1, 3])
def test_calibration_background_cache_flow_timings(
    node_runner_fixture, input_channel_count
):
    """Measure calibration, background extraction, and cache-hit node execution."""
    pixel_row_indices, pixel_column_indices = numpy.indices(
        (512, 512), dtype=numpy.float32
    )
    base_sky_plane = 100 + pixel_column_indices / 4 + pixel_row_indices / 8
    synthetic_sky_image = (
        base_sky_plane
        if input_channel_count == 1
        else numpy.stack(
            [base_sky_plane, base_sky_plane + 10, base_sky_plane + 20]
        )
    )
    stage_duration_records = []
    for calibration_iteration_index in range(6):
        exposure_offset_value = float(calibration_iteration_index % 2)
        published_input_references = node_runner_fixture.publish_fixture_images(
            {
                "image": synthetic_sky_image + 10 + exposure_offset_value,
                "master_dark": numpy.full_like(synthetic_sky_image, 10),
            }
        )
        calibration_start_time = perf_counter()
        calibration_execution_result = node_runner_fixture.run_registered_node(
            "AstroPhotoImageCalibrationV2", published_input_references
        )
        calibration_end_time = perf_counter()
        background_node_arguments = {
            "image": calibration_execution_result.refs[0]
        }
        background_node_identifier = "AstroPhotoBackgroundExtractionV2"
        background_execution_result = node_runner_fixture.run_registered_node(
            background_node_identifier, background_node_arguments
        )
        background_end_time = perf_counter()
        cache_hit_result = node_runner_fixture.run_registered_node(
            background_node_identifier, background_node_arguments
        )
        cache_hit_end_time = perf_counter()
        assert cache_hit_result.refs == background_execution_result.refs
        corrected_image_pixels, estimated_background_image = (
            node_runner_fixture.read_published_result(
                published_result_reference, is_formal_lease=True
            )[0]
            for published_result_reference in background_execution_result.refs
        )
        numpy.testing.assert_allclose(
            corrected_image_pixels + estimated_background_image,
            synthetic_sky_image + exposure_offset_value,
            atol=1e-4,
        )
        if calibration_iteration_index:
            stage_duration_records.append(
                (
                    calibration_end_time - calibration_start_time,
                    background_end_time - calibration_end_time,
                    cache_hit_end_time - background_end_time,
                )
            )
    for timing_stage_name, stage_duration_sample_seconds in zip(
        ("calibration", "background", "cache_hit"),
        zip(*stage_duration_records, strict=True),
        strict=True,
    ):
        print(
            f"channels={input_channel_count} {timing_stage_name}: "
            f"{median(stage_duration_sample_seconds) * 1000:.3f} ms"
        )
