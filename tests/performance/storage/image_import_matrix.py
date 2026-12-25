"""Large and small 16-bit image import matrix across representative formats."""

from __future__ import annotations

import shutil
import tempfile
from contextlib import nullcontext
from functools import partial
from operator import attrgetter, itemgetter
from pathlib import Path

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

from .import_profile import assert_import_plan_total

_IMAGE_FORMAT_LABELS = ("fits-uint16", "dng-uint16", "tiff-uint16", "png-uint16")
_IMAGE_FORMAT_EXTENSIONS = {
    "fits-uint16": ".fits",
    "dng-uint16": ".dng",
    "tiff-uint16": ".tiff",
    "png-uint16": ".png",
}
_REQUIRED_STAGE_NODES = frozenset(
    {
        "scenario.total",
        "workflow.import.preview",
        "workflow.import.commit",
        "workflow.import.execute",
        "workflow.import.conversion_window",
        "workflow.import.stage_members",
        "workflow.import.prepare_file",
        "media.convert",
        "media.convert_to_fits",
        "media.read_pixels",
        "media.native_pixels",
        "media.fits_create_hdu",
        "media.fits_read_raw",
        "file.source_fingerprint",
        "file.write_stage",
        "file.stream_write",
        "file.os.fsync",
        "file.create_asset_stage",
        "file.publish_asset_stage",
        "file.rename_directory_verified",
        "file.verify_manifest",
        "db.transaction.read",
        "db.transaction.write",
        "db.session_commit",
        "db.identity_verify",
        "db.sql",
        "db.orm_flush",
        "db.connection.connect",
        "workflow.import.receipt",
    }
)
_FORMAT_STAGE_NODES = {
    "fits-uint16": frozenset({"media.astropy_hdu_data", "media.fits_encode"}),
    "dng-uint16": frozenset({"media.rawpy_open", "media.raw_image_visible", "media.fits_encode"}),
    "tiff-uint16": frozenset({"media.tifffile_asarray", "media.fits_encode"}),
    "png-uint16": frozenset({"media.pillow_open", "media.pillow_tobytes", "media.fits_encode"}),
}


def _calculate_fits_size_bytes(image_width_pixels: int, image_height_pixels: int) -> int:
    """Calculate the conventional FITS byte size for one uint16 frame.

    Args:
        image_width_pixels: Frame width in pixels.
        image_height_pixels: Frame height in pixels.

    Returns:
        Total FITS size in bytes using 2880-byte blocks.
    """
    raw_pixel_bytes = image_width_pixels * image_height_pixels * 2
    return 2880 * (1 + (raw_pixel_bytes + 2879) // 2880)


def _calculate_expected_frame_pixels(base_frame_pixels: numpy.ndarray, frame_source_index: int) -> numpy.ndarray:
    """Produce expected uint16 pixels by varying the first two flat samples.

    Args:
        base_frame_pixels: Base frame pixels copied before applying sample changes.
        frame_source_index: Frame index used to derive two deterministic sample values.

    Returns:
        Expected frame pixels matching the generated source image.
    """
    expected_frame_pixels = base_frame_pixels.copy()
    expected_frame_pixels.flat[0] = frame_source_index % 60_000
    expected_frame_pixels.flat[1] = (frame_source_index * 7919) % 60_000
    return expected_frame_pixels


def _write_dng_frame_file(target_frame_path: Path, frame_pixel_samples: numpy.ndarray) -> None:
    """Write one synthetic Bayer DNG frame with minimal camera metadata.

    Args:
        target_frame_path: Destination path receiving the DNG frame.
        frame_pixel_samples: Two-dimensional uint16 Bayer samples to encode.
    """
    tifffile.imwrite(
        target_frame_path,
        frame_pixel_samples,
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
                    matrix_cell_sample for matrix_cell_value in (1, 0, 0, 0, 1, 0, 0, 0, 1) for matrix_cell_sample in (matrix_cell_value, 1)
                ),
                False,
            ),
            (50778, "H", 1, 21, False),
        ],
    )


def _write_import_matrix_dataset(
    dataset_root_path: Path,
    image_format_label: str,
    total_frame_count: int,
    image_width_pixels: int,
    image_height_pixels: int,
    random_seed_value: int,
    *,
    is_clean_fits_input: bool,
) -> tuple[list[Path], numpy.ndarray, int, dict[str, tuple[int, int]]]:
    """Generate representative source files for one 16-bit image format.

    Args:
        dataset_root_path: Temporary directory receiving the generated source files.
        image_format_label: Benchmark format label selecting the encoder.
        total_frame_count: Number of source frames to generate.
        image_width_pixels: Frame width in pixels.
        image_height_pixels: Frame height in pixels.
        random_seed_value: Seed controlling the deterministic base frame pixels.
        is_clean_fits_input: Whether FITS inputs omit the removable OBJECT header.

    Returns:
        Sorted source paths, base pixels, total input bytes and file stats by filename.
    """
    pixel_random_generator = numpy.random.default_rng(random_seed_value)
    base_frame_pixels = pixel_random_generator.integers(
        0,
        60_000,
        (image_height_pixels, image_width_pixels),
        dtype=numpy.uint16,
    )
    frame_file_extension = _IMAGE_FORMAT_EXTENSIONS[image_format_label]
    dataset_source_paths: list[Path] = []
    for frame_source_index in range(total_frame_count):
        frame_source_path = dataset_root_path / f"frame_{frame_source_index:05d}{frame_file_extension}"
        expected_frame_pixels = _calculate_expected_frame_pixels(base_frame_pixels, frame_source_index)
        if image_format_label == "fits-uint16":
            fits.writeto(
                frame_source_path,
                expected_frame_pixels,
                header=None if is_clean_fits_input else fits.Header({"OBJECT": "remove"}),
                overwrite=False,
            )
        elif image_format_label == "dng-uint16":
            _write_dng_frame_file(frame_source_path, expected_frame_pixels)
            if frame_source_index == 0:
                with rawpy.imread(str(frame_source_path)) as raw_image_reader:
                    assert numpy.array_equal(raw_image_reader.raw_image_visible, expected_frame_pixels)
        elif image_format_label == "tiff-uint16":
            tifffile.imwrite(frame_source_path, expected_frame_pixels)
        else:
            Image.fromarray(expected_frame_pixels).save(frame_source_path)
        dataset_source_paths.append(frame_source_path)
    dataset_source_paths.sort(key=attrgetter("name"))
    source_file_stats_by_name = {
        dataset_source_path.name: (
            dataset_source_path.stat().st_size,
            dataset_source_path.stat().st_mtime_ns,
        )
        for dataset_source_path in dataset_source_paths
    }
    return (
        dataset_source_paths,
        base_frame_pixels,
        sum(source_file_size_bytes for source_file_size_bytes, _ in source_file_stats_by_name.values()),
        source_file_stats_by_name,
    )


def _read_import_product_rows(isolated_benchmark_media: IsolatedMediaEnvironment) -> list[tuple[object, ...]]:
    """Read joined asset and managed-file product rows in publication order.

    Args:
        isolated_benchmark_media: Isolated benchmark media fixture owning the database.

    Returns:
        Product rows ordered by asset ID, position and managed file ID.
    """
    with isolated_benchmark_media.benchmark_database_manager.open_read_session() as database_read_session:
        return [
            (
                media_asset_record.media_asset_id,
                media_asset_record.asset_media_type,
                media_asset_record.media_asset_name,
                managed_file_record.managed_file_position,
                managed_file_record.managed_file_original_filename,
                managed_file_record.managed_file_stored_filename,
                managed_file_record.managed_file_format,
                managed_file_record.managed_file_size_bytes,
                managed_file_record.image_width_pixels,
                managed_file_record.image_height_pixels,
                managed_file_record.image_channel_count,
                managed_file_record.managed_file_bit_depth,
                managed_file_record.managed_file_sample_type,
            )
            for media_asset_record, managed_file_record in database_read_session.execute(
                select(MediaAssetRecord, ManagedFileRecord)
                .join(ManagedFileRecord, ManagedFileRecord.media_asset_id == MediaAssetRecord.media_asset_id)
                .order_by(
                    MediaAssetRecord.media_asset_id,
                    ManagedFileRecord.managed_file_position,
                    ManagedFileRecord.managed_file_id,
                )
            )
        ]


def _verify_fits_import_products(
    isolated_benchmark_media: IsolatedMediaEnvironment,
    *,
    import_media_type: str,
    dataset_source_paths: list[Path],
    base_frame_pixels: numpy.ndarray,
    image_width_pixels: int,
    image_height_pixels: int,
    is_full_pixel_check: bool,
) -> None:
    """Verify published FITS products, metadata, ordering and decoded pixels.

    Args:
        isolated_benchmark_media: Isolated benchmark media fixture owning storage and database.
        import_media_type: Imported media type, either image or sequence.
        dataset_source_paths: Original source paths in expected publication order.
        base_frame_pixels: Shared base pixels used to derive each frame expectation.
        image_width_pixels: Expected stored image width in pixels.
        image_height_pixels: Expected stored image height in pixels.
        is_full_pixel_check: Whether decoded FITS pixels are compared sample by sample.
    """
    total_frame_count = len(dataset_source_paths)
    published_fits_paths = list(isolated_benchmark_media.benchmark_storage_root.rglob("*.fits"))
    assert len(published_fits_paths) == total_frame_count, (len(published_fits_paths), total_frame_count)
    import_product_rows = _read_import_product_rows(isolated_benchmark_media)
    assert len(import_product_rows) == total_frame_count, (len(import_product_rows), total_frame_count)
    imported_media_asset_ids = {import_product_row[0] for import_product_row in import_product_rows}
    is_aggregate_media_asset = (
        len(imported_media_asset_ids) == 1 if import_media_type == "sequence" else len(imported_media_asset_ids) == total_frame_count
    )
    assert is_aggregate_media_asset, (import_media_type, len(imported_media_asset_ids), total_frame_count)
    source_filename_list = [dataset_source_path.name for dataset_source_path in dataset_source_paths]
    source_filename_to_index = {
        source_file_name: frame_source_index for frame_source_index, source_file_name in enumerate(source_filename_list)
    }
    assert {import_product_row[4] for import_product_row in import_product_rows} == set(source_filename_list)
    if import_media_type == "sequence":
        ordered_source_filenames = [import_product_row[4] for import_product_row in sorted(import_product_rows, key=itemgetter(3))]
        assert ordered_source_filenames == source_filename_list
    else:
        assert all(import_product_row[3] == 0 for import_product_row in import_product_rows)
    expected_fits_file_bytes = _calculate_fits_size_bytes(image_width_pixels, image_height_pixels)
    for (
        _,
        media_asset_type,
        media_asset_name,
        _,
        managed_file_original_name,
        managed_file_stored_name,
        managed_file_format,
        managed_file_size_bytes,
        managed_image_width_pixels,
        managed_image_height_pixels,
        image_channel_count,
        managed_file_bit_depth,
        managed_file_sample_type,
    ) in import_product_rows:
        assert managed_file_format == "fits"
        assert managed_image_width_pixels == image_width_pixels
        assert managed_image_height_pixels == image_height_pixels
        assert image_channel_count == 1
        assert managed_file_bit_depth == 16
        assert managed_file_sample_type == "uint16"
        assert managed_file_size_bytes == expected_fits_file_bytes
        managed_relative_key = isolated_benchmark_media.media_runtime_service.managed_media_paths.build_asset_relative_key(
            media_asset_type,
            media_asset_name,
            managed_file_stored_name,
        )
        managed_file_path = isolated_benchmark_media.media_runtime_service.managed_media_paths.resolve_managed_file_path(managed_relative_key)
        assert managed_file_path.stat().st_size == expected_fits_file_bytes
        if not is_full_pixel_check:
            continue
        expected_frame_pixels = _calculate_expected_frame_pixels(
            base_frame_pixels,
            source_filename_to_index[managed_file_original_name],
        )
        with fits.open(managed_file_path, memmap=False) as fits_hdu_list:
            assert len(fits_hdu_list) == 1
            assert "OBJECT" not in fits_hdu_list[0].header
            assert fits_hdu_list[0].data.dtype == numpy.uint16
            assert fits_hdu_list[0].data.shape == (image_height_pixels, image_width_pixels)
            assert numpy.array_equal(fits_hdu_list[0].data, expected_frame_pixels)


def _validate_stage_profile(
    benchmark_scenario_context: BenchmarkScenarioContext,
    variant_display_label: str,
    image_format_label: str,
) -> None:
    """Validate that profile rows include all required workflow and format stage nodes.

    Args:
        benchmark_scenario_context: Scenario context holding recorded profile rows.
        variant_display_label: Display label identifying the import variant.
        image_format_label: Benchmark format label selecting required format stages.
    """
    if benchmark_scenario_context.execution_mode_name != "profile":
        return
    profile_result_row = benchmark_scenario_context.measurement_row_records[-1]
    if profile_result_row.get("warmup"):
        return
    profiler_summary_record = profile_result_row.get("profile")
    assert isinstance(profiler_summary_record, dict), f"{variant_display_label}: missing Profile output"
    assert not profiler_summary_record.get("truncated"), f"{variant_display_label}: Profile exceeded max events"
    function_metric_records = profiler_summary_record.get("functions")
    assert isinstance(function_metric_records, dict), f"{variant_display_label}: missing function timings"
    expected_workflow_node = (
        "workflow.import.publish_unit" if variant_display_label.endswith("-sequence") else "workflow.import.publish_image_batch"
    )
    required_profile_nodes = _REQUIRED_STAGE_NODES.union(
        _FORMAT_STAGE_NODES[image_format_label],
        {expected_workflow_node},
    )
    if benchmark_scenario_context.scale_parameter_mapping.get("clean_fits"):
        conversion_profile_nodes = {
            profile_node_name for profile_node_name in required_profile_nodes if profile_node_name.startswith("media.")
        }
        assert not conversion_profile_nodes.intersection(function_metric_records), f"{variant_display_label}: clean FITS was re-encoded"
        required_profile_nodes = required_profile_nodes.difference(conversion_profile_nodes).union({"file.stage_copy"})
    missing_profile_nodes = sorted(required_profile_nodes.difference(function_metric_records))
    assert not missing_profile_nodes, f"{variant_display_label}: missing stage nodes {missing_profile_nodes}"


def _run_matrix_import_trial(
    benchmark_scenario_context: BenchmarkScenarioContext,
    benchmark_artifact_root: Path,
    *,
    variant_display_label: str,
    import_media_type: str,
    image_format_label: str,
    dataset_source_paths: list[Path],
    base_frame_pixels: numpy.ndarray,
    input_payload_bytes: int,
    source_file_stats_by_name: dict[str, tuple[int, int]],
    image_width_pixels: int,
    image_height_pixels: int,
    conversion_worker_count: int,
    checkpoint_window_count: int,
    trial_round_index: int,
    is_warmup_round: bool,
) -> None:
    """Run one measured image or sequence import trial for a format variant.

    Args:
        benchmark_scenario_context: Scenario context providing trial creation and measurement.
        benchmark_artifact_root: Artifact directory hosting the per-trial temporary directory.
        variant_display_label: Display label identifying the format and media type.
        import_media_type: Imported media type, either image or sequence.
        image_format_label: Benchmark format label selecting required profile stages.
        dataset_source_paths: Generated source paths in expected publication order.
        base_frame_pixels: Shared base pixels used to derive expected output frames.
        input_payload_bytes: Total byte size of generated source files.
        source_file_stats_by_name: Original source size and modification time by filename.
        image_width_pixels: Frame width in pixels.
        image_height_pixels: Frame height in pixels.
        conversion_worker_count: Number of conversion workers configured for the trial.
        checkpoint_window_count: Number of files converted per checkpoint window.
        trial_round_index: Zero-based round index within the variant.
        is_warmup_round: Whether the round is a warmup excluded from formal metrics.
    """
    total_frame_count = len(dataset_source_paths)
    with tempfile.TemporaryDirectory(
        prefix="image-matrix-run-",
        dir=benchmark_artifact_root,
    ) as trial_temporary_directory:
        isolated_benchmark_media = create_isolated_media_environment(
            Path(trial_temporary_directory),
            conversion_worker_count=conversion_worker_count,
            import_checkpoint_file_count=checkpoint_window_count,
        )
        try:
            benchmark_measurement_trial = benchmark_scenario_context.create_trial_context(
                variant_display_label,
                trial_round_index,
                is_declared_trial_warmup=is_warmup_round,
                declared_trial_load={
                    "format": image_format_label,
                    "media_type": import_media_type,
                    "count": total_frame_count,
                    "width": image_width_pixels,
                    "height": image_height_pixels,
                    "workers": conversion_worker_count,
                    "checkpoint": checkpoint_window_count,
                    "input_bytes": input_payload_bytes,
                },
                declared_trial_database=isolated_benchmark_media.benchmark_database_manager,
            )
            measured_phase_metrics = {
                "input_bytes": input_payload_bytes,
                "output_bytes": _calculate_fits_size_bytes(image_width_pixels, image_height_pixels) * total_frame_count,
            }
            import_media_request = MediaImportInput(
                media_type=import_media_type,
                source=HostPathsSource(
                    kind="host_paths",
                    paths=[str(dataset_source_path) for dataset_source_path in dataset_source_paths],
                ),
            )

            def run_matrix_import_round():
                """Run one matrix import operation under the trial profiler."""
                measurement_span_profiler = benchmark_measurement_trial.benchmark_profiler_engine
                scenario_span_scope = (
                    measurement_span_profiler.record_profile_span(
                        "scenario.total", declared_span_category="scenario"
                    )
                    if measurement_span_profiler is not None
                    else nullcontext()
                )
                with scenario_span_scope:
                    return run_inline_media_import(
                        isolated_benchmark_media,
                        import_media_request,
                        f"matrix-{variant_display_label}-{trial_round_index}",
                        measured_phase_metrics,
                        validate_import_plan_callback=partial(
                            assert_import_plan_total,
                            expected_plan_total=total_frame_count,
                        ),
                    )

            def validate_matrix_import_result(matrix_import_result) -> None:
                """Validate the completed matrix import receipt and published products.

                Args:
                    matrix_import_result: Tuple returned by the timed inline import operation.
                """
                _, import_completion_receipt, _ = matrix_import_result
                assert import_completion_receipt.operation_status_kind == "completed", str(import_completion_receipt)[:800]
                assert import_completion_receipt.failed_unit_count == 0
                assert import_completion_receipt.remaining_unit_count == 0
                if import_media_type == "sequence":
                    assert import_completion_receipt.created_asset_count == 1
                    assert import_completion_receipt.created_unit_results[0].asset_file_count == total_frame_count
                else:
                    assert import_completion_receipt.created_asset_count == total_frame_count
                    assert all(
                        created_asset_entry.asset_file_count == 1
                        for created_asset_entry in import_completion_receipt.created_unit_results
                    )
                _verify_fits_import_products(
                    isolated_benchmark_media,
                    import_media_type=import_media_type,
                    dataset_source_paths=dataset_source_paths,
                    base_frame_pixels=base_frame_pixels,
                    image_width_pixels=image_width_pixels,
                    image_height_pixels=image_height_pixels,
                    is_full_pixel_check=not is_warmup_round,
                )
                current_file_stats_by_name = {
                    dataset_source_path.name: (
                        dataset_source_path.stat().st_size,
                        dataset_source_path.stat().st_mtime_ns,
                    )
                    for dataset_source_path in dataset_source_paths
                }
                assert current_file_stats_by_name == source_file_stats_by_name, "Source files changed during import"

            benchmark_measurement_trial.measure_operation_call(
                run_matrix_import_round,
                validate_record_value_callback=validate_matrix_import_result,
                declared_check_record=f"{variant_display_label}: {total_frame_count} outputs match pixels, type, order and registration",
                collected_metric_records=measured_phase_metrics,
            )
            _validate_stage_profile(
                benchmark_scenario_context,
                variant_display_label,
                image_format_label,
            )
        finally:
            isolated_benchmark_media.close_isolated_environment()


def run_matrix_import_benchmark(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Run the four-format image import matrix across images and sequences.

    Args:
        benchmark_scenario_context: Scenario context providing scale, seed and mode.
    """
    benchmark_scale_parameters: dict[str, object] = (
        benchmark_scenario_context.scale_parameter_mapping
    )
    total_frame_count = int(benchmark_scale_parameters["count"])
    image_width_pixels = int(benchmark_scale_parameters["width"])
    image_height_pixels = int(benchmark_scale_parameters["height"])
    conversion_worker_count = int(benchmark_scale_parameters["workers"])
    checkpoint_window_count = int(benchmark_scale_parameters["checkpoint"])
    benchmark_artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    benchmark_artifact_root.mkdir(parents=True, exist_ok=True)
    required_free_disk_bytes = 2 * _calculate_fits_size_bytes(image_width_pixels, image_height_pixels) * total_frame_count + 2 * 1024**3
    available_free_disk_bytes = shutil.disk_usage(benchmark_artifact_root).free
    if available_free_disk_bytes < required_free_disk_bytes:
        raise RuntimeError(f"image import matrix requires {required_free_disk_bytes} free bytes, found {available_free_disk_bytes}")
    is_clean_fits_mode = bool(benchmark_scale_parameters.get("clean_fits", False))
    for image_format_label in ("fits-uint16",) if is_clean_fits_mode else _IMAGE_FORMAT_LABELS:
        with tempfile.TemporaryDirectory(
            prefix=f"image-matrix-{image_format_label}-",
            dir=benchmark_artifact_root,
        ) as dataset_temporary_directory:
            (
                dataset_source_paths,
                base_frame_pixels,
                input_payload_bytes,
                source_file_stats_by_name,
            ) = _write_import_matrix_dataset(
                Path(dataset_temporary_directory),
                image_format_label,
                total_frame_count,
                image_width_pixels,
                image_height_pixels,
                benchmark_scenario_context.random_generation_seed,
                is_clean_fits_input=is_clean_fits_mode,
            )
            for import_media_type in ("image", "sequence"):
                variant_display_label = f"{image_format_label}-{import_media_type}"
                for trial_round_index in range(
                    benchmark_scenario_context.warmup_trial_count
                    + benchmark_scenario_context.formal_trial_count
                ):
                    _run_matrix_import_trial(
                        benchmark_scenario_context,
                        benchmark_artifact_root,
                        variant_display_label=variant_display_label,
                        import_media_type=import_media_type,
                        image_format_label=image_format_label,
                        dataset_source_paths=dataset_source_paths,
                        base_frame_pixels=base_frame_pixels,
                        input_payload_bytes=input_payload_bytes,
                        source_file_stats_by_name=source_file_stats_by_name,
                        image_width_pixels=image_width_pixels,
                        image_height_pixels=image_height_pixels,
                        conversion_worker_count=conversion_worker_count,
                        checkpoint_window_count=checkpoint_window_count,
                        trial_round_index=trial_round_index,
                        is_warmup_round=trial_round_index
                        < benchmark_scenario_context.warmup_trial_count,
                    )


STORAGE_BENCHMARK_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="storage.image_import_matrix",
        scenario_layer_name="storage",
        business_domain_name="media_import",
        scenario_display_title="Four-format image import matrix",
        scenario_description_text="FITS, DNG, TIFF and PNG uint16 imports for large and small batches as independent Images and Sequences.",
        scenario_owner_name="tests/performance/storage",
        scenario_entry_file_path="tests/performance/storage/image_import_matrix.py",
        scenario_runner_callback=run_matrix_import_benchmark,
        scale_definitions_by_name={
            "smoke": {"count": 2, "width": 128, "height": 128, "workers": 4, "checkpoint": 64},
            "large-3": {"count": 3, "width": 6000, "height": 4000, "workers": 4, "checkpoint": 64},
            "small-100": {"count": 100, "width": 512, "height": 512, "workers": 4, "checkpoint": 64},
            "small-100-fits": {
                "count": 100,
                "width": 512,
                "height": 512,
                "workers": 4,
                "checkpoint": 64,
                "clean_fits": 1,
            },
            "large-30": {"count": 30, "width": 6000, "height": 4000, "workers": 4, "checkpoint": 64},
            "small-1000": {"count": 1000, "width": 512, "height": 512, "workers": 4, "checkpoint": 64},
        },
        default_scale_name="smoke",
        supported_execution_modes=("benchmark", "profile"),
        search_tag_names=("media", "fits", "dng", "tiff", "png", "import", "matrix", "stages", "profile"),
    ),
)
