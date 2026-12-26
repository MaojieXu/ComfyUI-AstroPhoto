"""Opt-in timings for Siril CLI discovery and autostretch processing."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy
import pytest
from astropy.io import fits

FULL_FRAME_DIMENSIONS_PIXELS = (6000, 4000)
BENCHMARK_IMAGE_SIZES = (
    ("1024", 1024, 1024),
    ("2048", 2048, 2048),
    ("4096", 4096, 4096),
    ("full-frame", *FULL_FRAME_DIMENSIONS_PIXELS),
)
WARMUP_RUN_COUNT = 1
MEASURED_RUN_COUNT = 5
BATCH_FRAME_COUNT = 4
BATCH_FRAME_SIDE_PIXELS = 1024
SHADOWS_CLIP_SIGMA = -2.8
TARGET_BACKGROUND_LEVEL = 0.25
IS_LINKED_CHANNELS = True
OUTPUT_SAMPLES_PER_AXIS = 64


def _return_without_cancellation() -> None:
    """Return without cancelling so benchmark operations run to completion."""
    return None


def _write_synthetic_fits(
    source_file_path: Path,
    image_width_pixels: int,
    image_height_pixels: int,
    source_frame_index: int = 0,
) -> None:
    """Write deterministic unsigned 16-bit synthetic FITS frame pixels.

    Args:
        source_file_path: Destination path for the synthetic FITS frame.
        image_width_pixels: Frame width in pixels.
        image_height_pixels: Frame height in pixels.
        source_frame_index: Frame index used to shift generated pixel values.
    """
    synthetic_frame_pixels = numpy.empty(
        (image_height_pixels, image_width_pixels), dtype=numpy.uint16
    )
    column_offsets_adu = numpy.arange(image_width_pixels, dtype=numpy.uint32)
    for pixel_row_index in range(image_height_pixels):
        synthetic_frame_pixels[pixel_row_index] = (
            1000
            + (
                column_offsets_adu
                + pixel_row_index * 7
                + source_frame_index * 257
            )
            % 50000
        )
    fits.writeto(
        source_file_path,
        synthetic_frame_pixels,
        header=fits.Header({"BUNIT": "ADU"}),
        overwrite=False,
    )


def _verify_fits_output(
    output_file_path: Path, expected_image_shape: tuple[int, int]
) -> None:
    """Verify the generated shape and sample a grid for non-finite pixels.

    Args:
        output_file_path: Generated FITS output path to inspect.
        expected_image_shape: Expected two-dimensional image shape.
    """
    assert output_file_path.is_file() and output_file_path.stat().st_size > 0
    with fits.open(
        output_file_path, memmap=True, do_not_scale_image_data=True
    ) as opened_fits_hdus:
        output_image_pixels = opened_fits_hdus[0].data
        assert output_image_pixels is not None
        assert output_image_pixels.shape == expected_image_shape
        row_stride_pixels = max(1, expected_image_shape[0] // OUTPUT_SAMPLES_PER_AXIS)
        column_stride_pixels = max(1, expected_image_shape[1] // OUTPUT_SAMPLES_PER_AXIS)
        sampled_pixel_values = output_image_pixels[::row_stride_pixels, ::column_stride_pixels]
        has_finite_samples = sampled_pixel_values.size > 0 and bool(numpy.isfinite(sampled_pixel_values).all())
        del sampled_pixel_values, output_image_pixels
    assert has_finite_samples


def _run_repeated_operation_timing[TMeasuredOperationResult](
    measured_operation_callback: Callable[[], TMeasuredOperationResult],
) -> tuple[list[TMeasuredOperationResult], list[float]]:
    """Run the selected Siril operation for the configured sample count.

    Args:
        measured_operation_callback: Callable executing one measured operation.

    Returns:
        Measured operation results and durations in milliseconds.
    """
    measured_operation_results: list[TMeasuredOperationResult] = []
    measured_duration_ms_values: list[float] = []
    for measurement_attempt_index in range(
        WARMUP_RUN_COUNT + MEASURED_RUN_COUNT
    ):
        start_time_seconds = perf_counter()
        measured_operation_output = measured_operation_callback()
        elapsed_time_ms = (perf_counter() - start_time_seconds) * 1000.0
        if measurement_attempt_index >= WARMUP_RUN_COUNT:
            measured_operation_results.append(measured_operation_output)
            measured_duration_ms_values.append(elapsed_time_ms)
    return measured_operation_results, measured_duration_ms_values


def _measure_single_autostretch(
    siril_command_driver,
    source_image_path: Path,
    target_directory_path: Path,
    timing_label_name: str,
    expected_image_shape: tuple[int, int],
) -> list[float]:
    """Measure repeated single-frame autostretch calls and verify each output.

    Args:
        siril_command_driver: Driver bound to the installed Siril CLI.
        source_image_path: Input synthetic fits frame path.
        target_directory_path: Directory receiving temporary result files.
        timing_label_name: Label prefix used in generated result file names.
        expected_image_shape: Expected result image shape.

    Returns:
        Measured autostretch durations in milliseconds.
    """
    measured_duration_ms_values: list[float] = []
    for measurement_attempt_index in range(
        WARMUP_RUN_COUNT + MEASURED_RUN_COUNT
    ):
        target_image_path = (
            target_directory_path
            / f"{timing_label_name}-{measurement_attempt_index}.fits"
        )
        target_image_path.unlink(missing_ok=True)
        start_time_seconds = perf_counter()
        try:
            siril_command_driver.run_autostretch_operation(
                source_image_path,
                target_image_path,
                shadows_clipping_value=SHADOWS_CLIP_SIGMA,
                target_background_value=TARGET_BACKGROUND_LEVEL,
                is_linked_channels=IS_LINKED_CHANNELS,
                operation_cancellation_callback=_return_without_cancellation,
            )
            elapsed_time_ms = (perf_counter() - start_time_seconds) * 1000.0
            _verify_fits_output(target_image_path, expected_image_shape)
        finally:
            target_image_path.unlink(missing_ok=True)
        if measurement_attempt_index >= WARMUP_RUN_COUNT:
            measured_duration_ms_values.append(elapsed_time_ms)
    return measured_duration_ms_values


@pytest.fixture(scope="module")
def installed_siril_driver():
    """Provide a driver bound to the installed Siril executable."""
    from astrophoto_software.siril.adapter import driver

    siril_executable_path = driver.detect_siril_executable()
    if siril_executable_path is None:
        pytest.skip("Siril CLI was not detected")
    validation_status_name, reported_version_text = (
        driver.validate_siril_executable(siril_executable_path)
    )
    assert validation_status_name == "ready", validation_status_name
    assert reported_version_text
    return driver.SirilCommandDriver(siril_executable_path)


@pytest.mark.parametrize(
    ("timing_label_name", "image_width_pixels", "image_height_pixels"),
    BENCHMARK_IMAGE_SIZES,
)
def test_autostretch_processing_sizes(
    installed_siril_driver,
    tmp_path,
    timing_label_name,
    image_width_pixels,
    image_height_pixels,
):
    """Measure median single-frame autostretch latency for each image size."""
    source_image_directory = tmp_path / "source"
    target_image_directory = tmp_path / "target"
    source_image_directory.mkdir()
    target_image_directory.mkdir()
    source_image_path = source_image_directory / "frame.fits"
    expected_image_shape = (image_height_pixels, image_width_pixels)
    _write_synthetic_fits(
        source_image_path, image_width_pixels, image_height_pixels
    )

    measured_duration_ms_values = _measure_single_autostretch(
        installed_siril_driver,
        source_image_path,
        target_image_directory,
        timing_label_name,
        expected_image_shape,
    )

    assert len(measured_duration_ms_values) == MEASURED_RUN_COUNT
    print(
        f"autostretch {image_width_pixels}x{image_height_pixels}: "
        f"median {median(measured_duration_ms_values):.3f} ms "
        f"over {MEASURED_RUN_COUNT} runs"
    )


def test_autostretch_batch_processing(installed_siril_driver, tmp_path):
    """Measure repeated batch autostretch processing across multiple frames."""
    source_image_directory = tmp_path / "source"
    target_image_directory = tmp_path / "target"
    source_image_directory.mkdir()
    target_image_directory.mkdir()
    source_image_paths = [
        source_image_directory / f"frame-{source_frame_index:02d}.fits"
        for source_frame_index in range(BATCH_FRAME_COUNT)
    ]
    for source_frame_index, source_image_path in enumerate(source_image_paths):
        _write_synthetic_fits(
            source_image_path,
            BATCH_FRAME_SIDE_PIXELS,
            BATCH_FRAME_SIDE_PIXELS,
            source_frame_index=source_frame_index,
        )

    measured_batch_duration_ms_values: list[float] = []
    for measurement_attempt_index in range(
        WARMUP_RUN_COUNT + MEASURED_RUN_COUNT
    ):
        target_image_paths = [
            target_image_directory
            / f"batch-{measurement_attempt_index}-{target_frame_index:02d}.fits"
            for target_frame_index in range(BATCH_FRAME_COUNT)
        ]
        for target_image_path in target_image_paths:
            target_image_path.unlink(missing_ok=True)
        start_time_seconds = perf_counter()
        try:
            for source_image_path, target_image_path in zip(
                source_image_paths, target_image_paths, strict=True
            ):
                installed_siril_driver.run_autostretch_operation(
                    source_image_path,
                    target_image_path,
                    shadows_clipping_value=SHADOWS_CLIP_SIGMA,
                    target_background_value=TARGET_BACKGROUND_LEVEL,
                    is_linked_channels=IS_LINKED_CHANNELS,
                    operation_cancellation_callback=_return_without_cancellation,
                )
            elapsed_time_ms = (perf_counter() - start_time_seconds) * 1000.0
            for target_image_path in target_image_paths:
                _verify_fits_output(
                    target_image_path,
                    (BATCH_FRAME_SIDE_PIXELS, BATCH_FRAME_SIDE_PIXELS),
                )
        finally:
            for target_image_path in target_image_paths:
                target_image_path.unlink(missing_ok=True)
        if measurement_attempt_index >= WARMUP_RUN_COUNT:
            measured_batch_duration_ms_values.append(elapsed_time_ms)

    per_frame_duration_ms_values = [
        measured_duration_ms / BATCH_FRAME_COUNT
        for measured_duration_ms in measured_batch_duration_ms_values
    ]
    print(
        f"autostretch batch {BATCH_FRAME_COUNT}x{BATCH_FRAME_SIDE_PIXELS}x"
        f"{BATCH_FRAME_SIDE_PIXELS}: "
        f"median total {median(measured_batch_duration_ms_values):.3f} ms, "
        f"per frame {median(per_frame_duration_ms_values):.3f} ms "
        f"over {MEASURED_RUN_COUNT} batches"
    )


def test_detect_and_version():
    """Measure local Siril detection and version checks."""
    from astrophoto_software.siril.adapter import driver

    detected_executable_paths, measured_detect_ms_values = (
        _run_repeated_operation_timing(driver.detect_siril_executable)
    )
    detected_executable_path = detected_executable_paths[0]
    assert all(candidate_executable_path == detected_executable_path for candidate_executable_path in detected_executable_paths), (
        detected_executable_paths
    )
    if detected_executable_path is None:
        print(
            f"detect: median {median(measured_detect_ms_values):.3f} ms; "
            "Siril CLI was not detected"
        )
        pytest.skip("Siril CLI was not detected")

    assert isinstance(detected_executable_path, Path)
    recorded_validation_results, measured_validation_ms_values = (
        _run_repeated_operation_timing(
            lambda: driver.validate_siril_executable(detected_executable_path)
        )
    )
    assert all(
        validation_status_name == "ready"
        for validation_status_name, _version_text_value in recorded_validation_results
    ), recorded_validation_results[0]
    reported_version_texts = [
        reported_version_text_value
        for _validation_status_value, reported_version_text_value in recorded_validation_results
    ]
    assert all(reported_version_texts)
    print(
        f"detect: median {median(measured_detect_ms_values):.3f} ms; "
        f"validate: median {median(measured_validation_ms_values):.3f} ms; "
        f"path={detected_executable_path}; version={reported_version_texts[0]}"
    )
