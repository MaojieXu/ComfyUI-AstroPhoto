"""Production media format coverage across image, RAW, SER and video imports."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import av
import numpy
import rawpy
import tifffile
from astropy.io import fits
from PIL import Image
from sqlalchemy import select
from tests.performance.support.media import (
    IsolatedMediaEnvironment,
    create_isolated_media_environment,
    run_inline_media_import,
)
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)

from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.media.decoding.ser import SER_HEADER_FORMAT as SER_FILE_HEADER

from .import_profile import assert_import_plan_total

_REQUIRED_STAGE_NODES = frozenset(
    {
        "scenario.total",
        "workflow.import.preview",
        "workflow.import.commit",
        "workflow.import.execute",
        "workflow.import.conversion_window",
        "workflow.import.publish_image_batch",
        "workflow.import.stage_members",
        "workflow.import.prepare_file",
        "media.convert",
        "media.convert_to_fits",
        "media.read_pixels",
        "file.write_stage",
        "file.os.fsync",
        "db.transaction.write",
        "db.commit",
        "workflow.import.receipt",
    }
)
_FORMAT_STAGE_NODES = {
    "fits-uint16": frozenset({"media.astropy_hdu_data", "media.fits_encode", "media.fits_read_raw"}),
    "fits-int16": frozenset({"media.astropy_hdu_data", "media.fits_encode", "media.fits_read_raw"}),
    "fits-float32": frozenset({"media.astropy_hdu_data", "media.fits_create_hdu", "media.fits_write_hdu", "media.fits_read_raw"}),
    "fits-extra-hdu": frozenset({"media.astropy_hdu_data", "media.fits_encode", "media.fits_read_raw"}),
    "tiff-uint16": frozenset({"media.tifffile_asarray", "media.fits_encode", "media.fits_read_raw"}),
    "tiff-rgb8": frozenset({"media.tifffile_asarray", "media.fits_encode", "media.fits_read_raw"}),
    "png-uint16": frozenset({"media.pillow_open", "media.pillow_tobytes", "media.fits_encode", "media.fits_read_raw"}),
    "png-uint8": frozenset({"media.pillow_open", "media.pillow_tobytes", "media.fits_encode", "media.fits_read_raw"}),
    "jpeg-rgb8": frozenset({"media.pillow_open", "media.pillow_tobytes", "media.fits_encode", "media.fits_read_raw"}),
    "dng-uint16": frozenset({"media.rawpy_open", "media.raw_image_visible", "media.fits_encode", "media.fits_read_raw"}),
}


@dataclass(frozen=True, slots=True)
class MediaFormatSampleRecord:
    """Describe one generated media sample and its expected decoded product."""

    format_display_label: str
    import_media_type: str
    sample_source_path: Path
    expected_pixel_values: numpy.ndarray | None
    expected_product_kind: str


def _write_media_format_samples(
    sample_root_path: Path,
    image_width_pixels: int,
    image_height_pixels: int,
    sample_frame_count: int,
    random_seed_value: int,
) -> tuple[list[MediaFormatSampleRecord], list[MediaFormatSampleRecord]]:
    """Generate valid and malformed media samples with their expected products.

    Args:
        sample_root_path: Temporary directory receiving generated media files.
        image_width_pixels: Source image width in pixels.
        image_height_pixels: Source image height in pixels.
        sample_frame_count: Number of frames encoded in SER and MP4 samples.
        random_seed_value: Seed controlling deterministic generated pixel values.

    Returns:
        Valid media sample records and malformed sample records expected to be rejected.
    """
    pixel_random_generator = numpy.random.default_rng(random_seed_value)
    mono_uint16_pixels = pixel_random_generator.integers(
        0,
        60_000,
        (image_height_pixels, image_width_pixels),
        dtype=numpy.uint16,
    )
    mono_uint8_pixels = pixel_random_generator.integers(
        0,
        256,
        (image_height_pixels, image_width_pixels),
        dtype=numpy.uint8,
    )
    mono_int16_pixels = pixel_random_generator.integers(
        -30_000,
        30_000,
        (image_height_pixels, image_width_pixels),
        dtype=numpy.int16,
    )
    mono_float32_pixels = (
        pixel_random_generator.random(
            (image_height_pixels, image_width_pixels),
            dtype=numpy.float32,
        )
        * 2000.0
        - 1000.0
    ).astype(numpy.float32)
    rgb_uint8_pixels = pixel_random_generator.integers(
        0,
        256,
        (image_height_pixels, image_width_pixels, 3),
        dtype=numpy.uint8,
    )
    valid_format_samples: list[MediaFormatSampleRecord] = []
    rejected_format_samples: list[MediaFormatSampleRecord] = []

    def append_format_sample(
        format_display_label: str,
        import_media_type: str,
        sample_source_path: Path,
        expected_pixel_values: numpy.ndarray | None,
        expected_product_kind: str,
    ) -> None:
        """Append one generated media sample record to the valid sample list.

        Args:
            format_display_label: Benchmark format label identifying the sample.
            import_media_type: Imported media type for the sample.
            sample_source_path: Path to the generated source file.
            expected_pixel_values: Expected decoded pixel array, or None for video samples.
            expected_product_kind: Expected published product kind, fits or ser.
        """
        valid_format_samples.append(
            MediaFormatSampleRecord(
                format_display_label=format_display_label,
                import_media_type=import_media_type,
                sample_source_path=sample_source_path,
                expected_pixel_values=expected_pixel_values,
                expected_product_kind=expected_product_kind,
            )
        )

    sample_source_path = sample_root_path / "mono.fits"
    fits.writeto(
        sample_source_path,
        mono_uint16_pixels,
        header=fits.Header({"OBJECT": "remove"}),
    )
    append_format_sample("fits-uint16", "image", sample_source_path, mono_uint16_pixels, "fits")

    sample_source_path = sample_root_path / "mono-int16.fits"
    fits.writeto(
        sample_source_path,
        mono_int16_pixels,
        header=fits.Header({"OBJECT": "remove"}),
    )
    append_format_sample("fits-int16", "image", sample_source_path, mono_int16_pixels, "fits")

    sample_source_path = sample_root_path / "mono-float32.fits"
    fits.writeto(
        sample_source_path,
        mono_float32_pixels,
        header=fits.Header({"OBJECT": "remove"}),
    )
    append_format_sample("fits-float32", "image", sample_source_path, mono_float32_pixels, "fits")

    sample_source_path = sample_root_path / "mono-extra-hdu.fits"
    fits.HDUList([fits.PrimaryHDU(mono_uint16_pixels), fits.ImageHDU(mono_uint16_pixels[:16, :16])]).writeto(sample_source_path)
    append_format_sample("fits-extra-hdu", "image", sample_source_path, mono_uint16_pixels, "fits")

    sample_source_path = sample_root_path / "mono.tiff"
    tifffile.imwrite(sample_source_path, mono_uint16_pixels)
    append_format_sample("tiff-uint16", "image", sample_source_path, mono_uint16_pixels, "fits")

    sample_source_path = sample_root_path / "color.tiff"
    tifffile.imwrite(sample_source_path, rgb_uint8_pixels)
    append_format_sample(
        "tiff-rgb8",
        "image",
        sample_source_path,
        numpy.moveaxis(rgb_uint8_pixels, -1, 0),
        "fits",
    )

    sample_source_path = sample_root_path / "mono16.png"
    Image.fromarray(mono_uint16_pixels).save(sample_source_path)
    append_format_sample("png-uint16", "image", sample_source_path, mono_uint16_pixels, "fits")

    sample_source_path = sample_root_path / "mono8.png"
    Image.fromarray(mono_uint8_pixels, mode="L").save(sample_source_path)
    append_format_sample("png-uint8", "image", sample_source_path, mono_uint8_pixels, "fits")

    sample_source_path = sample_root_path / "color.jpg"
    Image.fromarray(rgb_uint8_pixels, mode="RGB").save(sample_source_path, quality=95)
    with Image.open(sample_source_path) as decoded_sample_image:
        decoded_rgb_pixels = numpy.moveaxis(numpy.asarray(decoded_sample_image.convert("RGB")), -1, 0)
    append_format_sample("jpeg-rgb8", "image", sample_source_path, decoded_rgb_pixels, "fits")

    sample_source_path = sample_root_path / "mosaic.dng"
    tifffile.imwrite(
        sample_source_path,
        mono_uint16_pixels,
        photometric=32803,
        metadata=None,
        extratags=[
            (50706, "B", 4, (1, 4, 0, 0), False),
            (50707, "B", 4, (1, 1, 0, 0), False),
            (50708, "s", 0, "Benchmark camera", False),
            (33421, "H", 2, (2, 2), False),
            (33422, "B", 4, (0, 1, 1, 2), False),
            (50717, "I", 1, 16383, False),
            (
                50721,
                "2i",
                9,
                tuple(
                    matrix_sample_value
                    for matrix_cell_value in (1, 0, 0, 0, 1, 0, 0, 0, 1)
                    for matrix_sample_value in (matrix_cell_value, 1)
                ),
                False,
            ),
            (50778, "H", 1, 21, False),
        ],
    )
    with rawpy.imread(str(sample_source_path)) as raw_image_reader:
        assert numpy.array_equal(raw_image_reader.raw_image_visible, mono_uint16_pixels)
    append_format_sample("dng-uint16", "image", sample_source_path, mono_uint16_pixels, "fits")

    ser_image_width_pixels, ser_image_height_pixels = image_width_pixels // 4, image_height_pixels // 4
    sample_source_path = sample_root_path / "mono.ser"
    with sample_source_path.open("xb") as ser_output_stream:
        ser_output_stream.write(
            SER_FILE_HEADER.pack(
                b"LUCAM-RECORDER",
                0,
                0,
                0,
                ser_image_width_pixels,
                ser_image_height_pixels,
                16,
                sample_frame_count,
                b"",
                0,
                0,
            )
        )
        for sample_frame_index in range(sample_frame_count):
            source_ser_frame = mono_uint16_pixels[
                :ser_image_height_pixels,
                :ser_image_width_pixels,
            ].copy()
            source_ser_frame[0, 0] = sample_frame_index
            ser_output_stream.write(source_ser_frame.tobytes())
    append_format_sample("ser-uint16", "video", sample_source_path, None, "ser")

    sample_source_path = sample_root_path / "mono-timestamps.ser"
    frame_timestamp_ns_values = numpy.array(
        [10_000_000 + frame_timestamp_index * 10_000_000 for frame_timestamp_index in range(sample_frame_count)],
        dtype="<u8",
    )
    with sample_source_path.open("xb") as ser_output_stream:
        ser_output_stream.write(
            SER_FILE_HEADER.pack(
                b"LUCAM-RECORDER",
                0,
                0,
                0,
                ser_image_width_pixels,
                ser_image_height_pixels,
                16,
                sample_frame_count,
                b"",
                0,
                int(frame_timestamp_ns_values[0]),
            )
        )
        for sample_frame_index in range(sample_frame_count):
            source_ser_frame = mono_uint16_pixels[
                :ser_image_height_pixels,
                :ser_image_width_pixels,
            ].copy()
            source_ser_frame[0, 0] = sample_frame_index
            ser_output_stream.write(source_ser_frame.tobytes())
        ser_output_stream.write(frame_timestamp_ns_values.tobytes())
    append_format_sample("ser-timestamped", "video", sample_source_path, None, "ser")

    sample_source_path = sample_root_path / "rgb.mp4"
    with av.open(str(sample_source_path), "w") as encoded_video_container:
        encoded_video_stream = encoded_video_container.add_stream("libx264rgb", rate=24)
        encoded_video_stream.width = ser_image_width_pixels
        encoded_video_stream.height = ser_image_height_pixels
        encoded_video_stream.pix_fmt = "rgb24"
        encoded_video_stream.options = {"crf": "0", "preset": "ultrafast"}
        for sample_frame_index in range(sample_frame_count):
            encoded_frame_pixels = rgb_uint8_pixels[
                :ser_image_height_pixels,
                :ser_image_width_pixels,
            ].copy()
            encoded_frame_pixels[0, 0, 0] = sample_frame_index % 256
            for encoded_video_packet in encoded_video_stream.encode(av.VideoFrame.from_ndarray(encoded_frame_pixels, format="rgb24")):
                encoded_video_container.mux(encoded_video_packet)
        for encoded_video_packet in encoded_video_stream.encode():
            encoded_video_container.mux(encoded_video_packet)
    append_format_sample("mp4-rgb8", "video", sample_source_path, None, "ser")

    valid_fits_source_path = sample_root_path / "mono.fits"
    truncated_fits_source_path = sample_root_path / "truncated.fits"
    valid_fits_file_bytes = valid_fits_source_path.read_bytes()
    truncated_fits_source_path.write_bytes(valid_fits_file_bytes[: len(valid_fits_file_bytes) // 2])
    rejected_format_samples.append(
        MediaFormatSampleRecord(
            format_display_label="reject-truncated-fits",
            import_media_type="image",
            sample_source_path=truncated_fits_source_path,
            expected_pixel_values=None,
            expected_product_kind="blocked",
        )
    )

    truncated_ser_source_path = sample_root_path / "truncated.ser"
    valid_ser_file_bytes = (sample_root_path / "mono.ser").read_bytes()
    truncated_ser_source_path.write_bytes(valid_ser_file_bytes[:-2])
    rejected_format_samples.append(
        MediaFormatSampleRecord(
            format_display_label="reject-truncated-ser",
            import_media_type="video",
            sample_source_path=truncated_ser_source_path,
            expected_pixel_values=None,
            expected_product_kind="blocked",
        )
    )
    return valid_format_samples, rejected_format_samples


def _read_published_product_file(isolated_benchmark_media: IsolatedMediaEnvironment) -> tuple[str, Path, int]:
    """Read the single published product file metadata and resolve its path.

    Args:
        isolated_benchmark_media: Isolated benchmark media fixture owning runtime and database.

    Returns:
        Published asset name, resolved managed file path and recorded byte size.
    """
    with isolated_benchmark_media.benchmark_database_manager.open_read_session() as database_read_session:
        (
            media_asset_name,
            import_media_type,
            managed_file_stored_name,
            managed_file_size_bytes,
        ) = database_read_session.execute(
            select(
                MediaAssetRecord.media_asset_name,
                MediaAssetRecord.asset_media_type,
                ManagedFileRecord.managed_file_stored_filename,
                ManagedFileRecord.managed_file_size_bytes,
            ).join(
                ManagedFileRecord,
                ManagedFileRecord.media_asset_id == MediaAssetRecord.media_asset_id,
            )
        ).one()
        managed_relative_key = isolated_benchmark_media.media_runtime_service.managed_media_paths.build_asset_relative_key(
            import_media_type,
            media_asset_name,
            managed_file_stored_name,
        )
        return (
            media_asset_name,
            isolated_benchmark_media.media_runtime_service.managed_media_paths.resolve_managed_file_path(managed_relative_key),
            int(managed_file_size_bytes),
        )


def _verify_published_fits_file(
    isolated_benchmark_media: IsolatedMediaEnvironment,
    expected_pixel_values: numpy.ndarray,
) -> None:
    """Verify a published FITS file's header removal, dtype, shape and pixels.

    Args:
        isolated_benchmark_media: Isolated benchmark media fixture owning storage and database.
        expected_pixel_values: Expected decoded pixel array for the imported sample.
    """
    _, published_product_path, managed_file_size_bytes = _read_published_product_file(isolated_benchmark_media)
    with fits.open(published_product_path, memmap=False) as published_fits_hdu_list:
        assert len(published_fits_hdu_list) == 1, len(published_fits_hdu_list)
        assert "OBJECT" not in published_fits_hdu_list[0].header
        published_pixel_data = published_fits_hdu_list[0].data
        assert published_pixel_data.dtype.name == expected_pixel_values.dtype.name, (
            published_pixel_data.dtype,
            expected_pixel_values.dtype,
        )
        assert published_pixel_data.shape == expected_pixel_values.shape, (
            published_pixel_data.shape,
            expected_pixel_values.shape,
        )
        assert numpy.array_equal(published_pixel_data, expected_pixel_values)
    assert managed_file_size_bytes == published_product_path.stat().st_size


def _verify_published_video_file(
    isolated_benchmark_media: IsolatedMediaEnvironment,
    format_sample_record: MediaFormatSampleRecord,
) -> None:
    """Verify a published SER product against its regenerated source content.

    Args:
        isolated_benchmark_media: Isolated benchmark media fixture owning storage and database.
        format_sample_record: Generated source sample record matching the imported video.
    """
    _, published_product_path, managed_file_size_bytes = _read_published_product_file(isolated_benchmark_media)
    assert published_product_path.suffix == ".ser"
    if format_sample_record.format_display_label.startswith("ser-"):
        assert published_product_path.read_bytes() == format_sample_record.sample_source_path.read_bytes()
    else:
        with (
            format_sample_record.sample_source_path.open("rb") as source_video_stream,
            published_product_path.open("rb") as published_video_stream,
        ):
            ser_file_header_fields = SER_FILE_HEADER.unpack(published_video_stream.read(SER_FILE_HEADER.size))
            decoded_video_container = av.open(source_video_stream)
            try:
                decoded_video_stream = decoded_video_container.streams.video[0]
                expected_frame_count = int(ser_file_header_fields[7])
                assert ser_file_header_fields[0] == b"LUCAM-RECORDER" and ser_file_header_fields[2] in (100, 101)
                assert ser_file_header_fields[6] == 8
                decoded_frame_count = 0
                for decoded_video_frame in decoded_video_container.decode(decoded_video_stream):
                    decoded_frame_pixels = numpy.ascontiguousarray(decoded_video_frame.to_ndarray(format="rgb24"))
                    assert published_video_stream.read(decoded_frame_pixels.nbytes) == decoded_frame_pixels.tobytes(), decoded_frame_count
                    decoded_frame_count += 1
                assert decoded_frame_count == expected_frame_count
                assert not published_video_stream.read(1)
            finally:
                decoded_video_container.close()
    assert managed_file_size_bytes == published_product_path.stat().st_size


def _validate_format_stage_profile(
    benchmark_scenario_context: BenchmarkScenarioContext,
    format_sample_record: MediaFormatSampleRecord,
) -> None:
    """Validate that a profile row contains every required stage node for the sample.

    Args:
        benchmark_scenario_context: Scenario context holding recorded profile rows.
        format_sample_record: Media sample record identifying expected format stages.
    """
    if benchmark_scenario_context.execution_mode_name != "profile":
        return
    profile_result_row = benchmark_scenario_context.measurement_row_records[-1]
    if profile_result_row.get("warmup"):
        return
    profiler_summary_record = profile_result_row.get("profile")
    assert isinstance(profiler_summary_record, dict), f"{format_sample_record.format_display_label}: missing Profile output"
    function_metric_records = profiler_summary_record.get("functions")
    assert isinstance(function_metric_records, dict), f"{format_sample_record.format_display_label}: missing function timings"
    required_profile_nodes = _REQUIRED_STAGE_NODES.union(_FORMAT_STAGE_NODES[format_sample_record.format_display_label])
    missing_profile_nodes = sorted(required_profile_nodes.difference(function_metric_records))
    assert not missing_profile_nodes, f"{format_sample_record.format_display_label}: missing stage nodes {missing_profile_nodes}"


def _run_format_import(
    benchmark_scenario_context: BenchmarkScenarioContext,
    format_sample_record: MediaFormatSampleRecord,
    benchmark_artifact_root: Path,
) -> None:
    """Run one warmed or formal benchmark trial for a valid media format sample.

    Args:
        benchmark_scenario_context: Scenario context providing scale, seed and trial measurement.
        format_sample_record: Valid generated media sample and its expected product.
        benchmark_artifact_root: Artifact directory hosting the per-trial temporary directory.
    """
    for trial_round_index in range(
        benchmark_scenario_context.warmup_trial_count
        + benchmark_scenario_context.formal_trial_count
    ):
        is_warmup_round = (
            trial_round_index < benchmark_scenario_context.warmup_trial_count
        )
        with tempfile.TemporaryDirectory(
            prefix="format-bench-",
            dir=benchmark_artifact_root,
        ) as trial_temporary_directory:
            isolated_benchmark_media = create_isolated_media_environment(Path(trial_temporary_directory))
            benchmark_measurement_trial = benchmark_scenario_context.create_trial_context(
                format_sample_record.format_display_label,
                trial_round_index,
                is_declared_trial_warmup=is_warmup_round,
                declared_trial_load={
                    "media_type": format_sample_record.import_media_type,
                    "input_bytes": format_sample_record.sample_source_path.stat().st_size,
                    "product": format_sample_record.expected_product_kind,
                },
                declared_trial_database=isolated_benchmark_media.benchmark_database_manager,
            )
            measured_phase_metrics: dict[str, float | int] = {"input_bytes": format_sample_record.sample_source_path.stat().st_size}
            try:
                import_media_request = MediaImportInput(
                    media_type=format_sample_record.import_media_type,
                    source=HostPathsSource(
                        kind="host_paths",
                        paths=[str(format_sample_record.sample_source_path)],
                    ),
                )

                def run_format_import_round(
                    *,
                    trial_round_index: int = trial_round_index,
                    isolated_benchmark_media=isolated_benchmark_media,
                    measured_phase_metrics: dict[str, float | int] = measured_phase_metrics,
                    import_media_request: MediaImportInput = import_media_request,
                    benchmark_measurement_trial=benchmark_measurement_trial,
                ):
                    """Run one timed format import operation and fetch its product path.

                    Args:
                        trial_round_index: Zero-based round index used in the idempotency key.
                        isolated_benchmark_media: Isolated media runtime fixture for this round.
                        measured_phase_metrics: Mutable phase metrics updated with output bytes.
                        import_media_request: Prepared import request for this media sample.
                        benchmark_measurement_trial: Trial context providing the optional profiler.

                    Returns:
                        The completed import receipt returned by the inline import helper.
                    """
                    measurement_span_profiler = benchmark_measurement_trial.benchmark_profiler_engine
                    scenario_span_scope = (
                        measurement_span_profiler.record_profile_span(
                            "scenario.total", declared_span_category="scenario"
                        )
                        if measurement_span_profiler is not None
                        else nullcontext()
                    )
                    with scenario_span_scope:
                        _, import_completion_receipt, _ = run_inline_media_import(
                            isolated_benchmark_media,
                            import_media_request,
                            f"format-{format_sample_record.format_display_label}-{trial_round_index}",
                            measured_phase_metrics,
                            validate_import_plan_callback=partial(assert_import_plan_total, expected_plan_total=1),
                        )
                    _, published_product_path, _ = _read_published_product_file(isolated_benchmark_media)
                    measured_phase_metrics["output_bytes"] = published_product_path.stat().st_size
                    return import_completion_receipt

                def validate_format_import_receipt(
                    import_completion_receipt,
                    *,
                    isolated_benchmark_media=isolated_benchmark_media,
                ) -> None:
                    """Validate a completed media format import receipt and its product.

                    Args:
                        import_completion_receipt: Receipt returned by the timed import operation.
                        isolated_benchmark_media: Isolated media fixture owning the published product.
                    """
                    assert (
                        import_completion_receipt.operation_status_kind == "completed"
                        and import_completion_receipt.created_asset_count == 1
                    )
                    assert (
                        import_completion_receipt.failed_unit_count == 0
                        and import_completion_receipt.remaining_unit_count == 0
                    )
                    if format_sample_record.expected_product_kind == "fits":
                        assert format_sample_record.expected_pixel_values is not None
                        _verify_published_fits_file(
                            isolated_benchmark_media,
                            format_sample_record.expected_pixel_values,
                        )
                    else:
                        _verify_published_video_file(
                            isolated_benchmark_media,
                            format_sample_record,
                        )

                benchmark_measurement_trial.measure_operation_call(
                    run_format_import_round,
                    validate_record_value_callback=validate_format_import_receipt,
                    declared_check_record=f"{format_sample_record.format_display_label}: decoded product matches source content",
                    collected_metric_records=measured_phase_metrics,
                )
            finally:
                isolated_benchmark_media.close_isolated_environment()


def _run_rejected_format_import(
    benchmark_scenario_context: BenchmarkScenarioContext,
    format_sample_record: MediaFormatSampleRecord,
    benchmark_artifact_root: Path,
) -> None:
    """Run benchmark trials that verify malformed samples are blocked at preview.

    Args:
        benchmark_scenario_context: Scenario context providing scale, seed and trial measurement.
        format_sample_record: Malformed generated sample record expected to be rejected.
        benchmark_artifact_root: Artifact directory hosting the per-trial temporary directory.
    """
    for trial_round_index in range(
        benchmark_scenario_context.warmup_trial_count
        + benchmark_scenario_context.formal_trial_count
    ):
        is_warmup_round = (
            trial_round_index < benchmark_scenario_context.warmup_trial_count
        )
        with tempfile.TemporaryDirectory(
            prefix="reject-bench-",
            dir=benchmark_artifact_root,
        ) as trial_temporary_directory:
            isolated_benchmark_media = create_isolated_media_environment(Path(trial_temporary_directory))
            benchmark_measurement_trial = benchmark_scenario_context.create_trial_context(
                format_sample_record.format_display_label,
                trial_round_index,
                is_declared_trial_warmup=is_warmup_round,
                declared_trial_load={
                    "media_type": format_sample_record.import_media_type,
                    "input_bytes": format_sample_record.sample_source_path.stat().st_size,
                    "expected": "blocked",
                },
                declared_trial_database=isolated_benchmark_media.benchmark_database_manager,
            )
            measured_phase_metrics: dict[str, float] = {}
            try:
                import_media_request = MediaImportInput(
                    media_type=format_sample_record.import_media_type,
                    source=HostPathsSource(
                        kind="host_paths",
                        paths=[str(format_sample_record.sample_source_path)],
                    ),
                )

                def run_rejected_format_import(
                    *,
                    isolated_benchmark_media=isolated_benchmark_media,
                    measured_phase_metrics: dict[str, float] = measured_phase_metrics,
                    import_media_request: MediaImportInput = import_media_request,
                ):
                    """Submit a malformed sample to preview and return the blocked plan.

                    Args:
                        isolated_benchmark_media: Isolated media runtime fixture for this round.
                        measured_phase_metrics: Mutable metrics receiving preview timing and blocked flag.
                        import_media_request: Prepared import request for the malformed sample.

                    Returns:
                        The blocked preview plan produced by the import preview service.
                    """
                    from astrophoto.services.media.imports.preview import build_import_preview

                    preview_start_seconds = time.perf_counter()
                    import_preview_plan = build_import_preview(
                        isolated_benchmark_media.media_runtime_service,
                        import_media_request,
                    )
                    measured_phase_metrics["preview_ms"] = (time.perf_counter() - preview_start_seconds) * 1000
                    measured_phase_metrics["blocked"] = 1
                    return import_preview_plan

                def validate_rejected_import_plan(import_preview_plan) -> None:
                    """Assert that a malformed sample's preview plan is blocked.

                    Args:
                        import_preview_plan: Preview plan returned for the malformed sample.
                    """
                    assert (
                        not import_preview_plan.is_import_allowed
                        and import_preview_plan.import_plan_blocker_messages
                    ), import_preview_plan
                    assert import_preview_plan.import_plan_state == "blocked"

                benchmark_measurement_trial.measure_operation_call(
                    run_rejected_format_import,
                    validate_record_value_callback=validate_rejected_import_plan,
                    declared_check_record=f"{format_sample_record.format_display_label}: malformed payload is rejected during preview",
                    collected_metric_records=measured_phase_metrics,
                )
            finally:
                isolated_benchmark_media.close_isolated_environment()


def run_media_format_benchmark(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Run the production media format coverage benchmark across all formats.

    Args:
        benchmark_scenario_context: Scenario context providing scale, seed and mode.
    """
    benchmark_scale_parameters: dict[str, object] = (
        benchmark_scenario_context.scale_parameter_mapping
    )
    benchmark_artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    benchmark_artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="format-dataset-",
        dir=benchmark_artifact_root,
    ) as dataset_temporary_directory:
        valid_format_samples, rejected_format_samples = _write_media_format_samples(
            Path(dataset_temporary_directory),
            int(benchmark_scale_parameters["width"]),
            int(benchmark_scale_parameters["height"]),
            int(benchmark_scale_parameters["frames"]),
            benchmark_scenario_context.random_generation_seed,
        )
        selected_valid_samples = valid_format_samples
        if benchmark_scenario_context.execution_mode_name == "trace":
            selected_valid_samples = [
                format_sample_record
                for format_sample_record in valid_format_samples
                if format_sample_record.format_display_label == "mp4-rgb8"
            ]
            rejected_format_samples = []
        for selected_format_sample in selected_valid_samples:
            _run_format_import(
                benchmark_scenario_context,
                selected_format_sample,
                benchmark_artifact_root,
            )
        if benchmark_scenario_context.execution_mode_name != "trace":
            for rejected_format_sample in rejected_format_samples:
                _run_rejected_format_import(
                    benchmark_scenario_context,
                    rejected_format_sample,
                    benchmark_artifact_root,
                )


def run_image_stages(benchmark_scenario_context: BenchmarkScenarioContext) -> None:
    """Run image-only format imports and validate stage profile coverage.

    Args:
        benchmark_scenario_context: Scenario context providing scale, seed and mode.
    """
    benchmark_scale_parameters: dict[str, object] = (
        benchmark_scenario_context.scale_parameter_mapping
    )
    benchmark_artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    benchmark_artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="image-stage-dataset-",
        dir=benchmark_artifact_root,
    ) as dataset_temporary_directory:
        valid_format_samples, _ = _write_media_format_samples(
            Path(dataset_temporary_directory),
            int(benchmark_scale_parameters["width"]),
            int(benchmark_scale_parameters["height"]),
            int(benchmark_scale_parameters["frames"]),
            benchmark_scenario_context.random_generation_seed,
        )
        for selected_format_sample in (
            candidate_format_sample
            for candidate_format_sample in valid_format_samples
            if candidate_format_sample.import_media_type == "image"
        ):
            _run_format_import(
                benchmark_scenario_context,
                selected_format_sample,
                benchmark_artifact_root,
            )
            _validate_format_stage_profile(
                benchmark_scenario_context,
                selected_format_sample,
            )


STORAGE_BENCHMARK_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="storage.media_formats",
        scenario_layer_name="storage",
        business_domain_name="media_decoding",
        scenario_display_title="Media format decoding and conversion coverage",
        scenario_description_text="FITS, TIFF, PNG, JPEG, DNG, SER and MP4 with precision, RGB, extra-HDU, timestamp and truncation cases.",
        scenario_owner_name="tests/performance/storage",
        scenario_entry_file_path="tests/performance/storage/media_formats.py",
        scenario_runner_callback=run_media_format_benchmark,
        scale_definitions_by_name={
            "smoke": {"width": 256, "height": 256, "frames": 3},
            "standard": {"width": 1024, "height": 768, "frames": 24},
            "large": {"width": 3072, "height": 2048, "frames": 64},
        },
        search_tag_names=("media", "fits", "raw", "tiff", "png", "jpeg", "ser", "video"),
    ),
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="storage.image_import_stages",
        scenario_layer_name="storage",
        business_domain_name="media_import",
        scenario_display_title="Image import stage timings by format",
        scenario_description_text="Per-format production import with node-level Profile timings for FITS, TIFF, PNG, JPEG and DNG images.",
        scenario_owner_name="tests/performance/storage",
        scenario_entry_file_path="tests/performance/storage/media_formats.py",
        scenario_runner_callback=run_image_stages,
        scale_definitions_by_name={
            "smoke": {"width": 256, "height": 256, "frames": 1},
            "standard": {"width": 1024, "height": 768, "frames": 1},
            "detail": {"width": 3072, "height": 2048, "frames": 1},
        },
        default_scale_name="standard",
        supported_execution_modes=("benchmark", "profile"),
        search_tag_names=("media", "fits", "raw", "tiff", "png", "jpeg", "stages", "profile"),
    ),
)
