"""Detailed production FITS import benchmark for V01-V12."""

from __future__ import annotations

import tempfile
from contextlib import nullcontext
from functools import partial
from operator import attrgetter
from pathlib import Path

import numpy
from astropy.io import fits
from sqlalchemy import select
from tests.performance.support.media import create_isolated_media_environment, run_inline_media_import
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)

from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.media import MediaLibraryService

from .import_profile import assert_import_plan_total


def _build_import_variants(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> list[tuple[str, str, int, int]]:
    """Build the FITS import variants required by the active benchmark scale.

    Args:
        benchmark_scenario_context: Scenario context providing scale, mode and parameters.

    Returns:
        Tuples containing display label, media type, conversion workers and checkpoint window.
    """
    benchmark_scale_parameters: dict[str, object] = (
        benchmark_scenario_context.scale_parameter_mapping
    )
    if benchmark_scenario_context.execution_mode_name == "trace":
        return [
            (
                "image-parallel",
                "image",
                int(benchmark_scale_parameters["workers"]),
                int(benchmark_scale_parameters["checkpoint"]),
            ),
            (
                "sequence-parallel",
                "sequence",
                int(benchmark_scale_parameters["workers"]),
                int(benchmark_scale_parameters["checkpoint"]),
            ),
        ]
    import_variant_specs = [
        (
            "image-serial",
            "image",
            1,
            int(benchmark_scale_parameters["checkpoint"]),
        ),
        (
            "image-parallel",
            "image",
            int(benchmark_scale_parameters["workers"]),
            int(benchmark_scale_parameters["checkpoint"]),
        ),
        (
            "sequence-serial",
            "sequence",
            1,
            int(benchmark_scale_parameters["checkpoint"]),
        ),
        (
            "sequence-parallel",
            "sequence",
            int(benchmark_scale_parameters["workers"]),
            int(benchmark_scale_parameters["checkpoint"]),
        ),
    ]
    if benchmark_scenario_context.selected_scale_name != "large":
        for checkpoint_window_count in benchmark_scale_parameters["checkpoints"]:
            if int(checkpoint_window_count) != int(benchmark_scale_parameters["checkpoint"]):
                import_variant_specs.append(
                    (
                        f"sequence-window-{int(checkpoint_window_count)}",
                        "sequence",
                        int(benchmark_scale_parameters["workers"]),
                        int(checkpoint_window_count),
                    )
                )
    return import_variant_specs


def _write_fits_datasets(
    benchmark_root_path: Path,
    total_frame_count: int,
    image_width_pixels: int,
    image_height_pixels: int,
    random_seed_value: int,
) -> tuple[list[Path], dict[str, int], int]:
    """Create deterministic FITS source frames and return paths, values and byte size.

    Args:
        benchmark_root_path: Temporary dataset directory receiving generated FITS files.
        total_frame_count: Number of FITS source files to generate.
        image_width_pixels: Frame width in pixels.
        image_height_pixels: Frame height in pixels.
        random_seed_value: Seed controlling deterministic constant pixel values.

    Returns:
        Source paths sorted by filename, pixel values by filename and total input bytes.
    """
    source_dataset_directory = benchmark_root_path / "sources"
    source_dataset_directory.mkdir(parents=True)
    dataset_source_paths: list[Path] = []
    expected_frame_values: dict[str, int] = {}
    pixel_random_generator = numpy.random.default_rng(random_seed_value)
    for frame_source_index in range(total_frame_count):
        frame_pixel_value = int(pixel_random_generator.integers(0, 60_000))
        source_frame_pixels = numpy.full((image_height_pixels, image_width_pixels), frame_pixel_value, dtype=numpy.uint16)
        frame_source_path = source_dataset_directory / f"frame_{frame_source_index:05d}.fits"
        fits.writeto(
            frame_source_path,
            source_frame_pixels,
            header=fits.Header({"OBJECT": "remove"}),
            overwrite=True,
        )
        dataset_source_paths.append(frame_source_path)
        expected_frame_values[frame_source_path.name] = frame_pixel_value
    dataset_source_paths.sort(key=attrgetter("name"))
    return (
        dataset_source_paths,
        expected_frame_values,
        sum(dataset_source_path.stat().st_size for dataset_source_path in dataset_source_paths),
    )


def _assert_fits_import_products(
    benchmark_database_manager: DatabaseTransactionManager,
    media_runtime_service: MediaLibraryService,
    benchmark_storage_root: Path,
    *,
    import_media_type: str,
    expected_frame_values: dict[str, int],
    image_width_pixels: int,
    image_height_pixels: int,
) -> None:
    """Verify persisted product rows, stored FITS headers, pixels and ordering.

    Args:
        benchmark_database_manager: Database manager used to read persisted import rows.
        media_runtime_service: Media runtime resolving managed relative keys to paths.
        benchmark_storage_root: Benchmark storage root searched for published FITS files.
        import_media_type: Imported media type, either image or sequence.
        expected_frame_values: Expected constant uint16 pixel value per original filename.
        image_width_pixels: Expected stored image width in pixels.
        image_height_pixels: Expected stored image height in pixels.
    """
    published_fits_paths = sorted(benchmark_storage_root.rglob("*.fits"))
    assert len(published_fits_paths) == len(expected_frame_values), (
        len(published_fits_paths),
        len(expected_frame_values),
    )
    with benchmark_database_manager.open_read_session() as database_read_session:
        joined_media_file_rows = list(
            (
                media_asset_record.media_asset_id,
                media_asset_record.asset_media_type,
                media_asset_record.media_asset_name,
                managed_file_record.managed_file_position,
                managed_file_record.managed_file_original_filename,
                managed_file_record.managed_file_stored_filename,
                managed_file_record.managed_file_format,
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
        )
    assert len(joined_media_file_rows) == len(expected_frame_values), (
        len(joined_media_file_rows),
        len(expected_frame_values),
    )
    if import_media_type == "sequence":
        assert len({joined_media_file_row[0] for joined_media_file_row in joined_media_file_rows}) == 1
        assert [joined_media_file_row[4] for joined_media_file_row in joined_media_file_rows] == sorted(expected_frame_values)
        assert [joined_media_file_row[3] for joined_media_file_row in joined_media_file_rows] == list(range(len(expected_frame_values)))
    else:
        assert len({joined_media_file_row[0] for joined_media_file_row in joined_media_file_rows}) == len(expected_frame_values)
        assert all(joined_media_file_row[3] == 0 for joined_media_file_row in joined_media_file_rows)
        assert {joined_media_file_row[4] for joined_media_file_row in joined_media_file_rows} == set(expected_frame_values)
    for (
        _,
        media_asset_type,
        media_asset_name,
        _,
        managed_file_original_name,
        managed_file_stored_name,
        managed_file_format,
        managed_image_width_pixels,
        managed_image_height_pixels,
        image_channel_count,
        managed_file_bit_depth,
        managed_file_sample_type,
    ) in joined_media_file_rows:
        assert managed_file_format == "fits"
        assert managed_image_width_pixels == image_width_pixels
        assert managed_image_height_pixels == image_height_pixels
        assert image_channel_count == 1
        assert managed_file_bit_depth == 16
        assert managed_file_sample_type == "uint16"
        managed_relative_key = media_runtime_service.managed_media_paths.build_asset_relative_key(
            media_asset_type,
            media_asset_name,
            managed_file_stored_name,
        )
        managed_file_path = media_runtime_service.managed_media_paths.resolve_managed_file_path(managed_relative_key)
        with fits.open(managed_file_path, memmap=False) as fits_hdu_list:
            assert len(fits_hdu_list) == 1
            assert "OBJECT" not in fits_hdu_list[0].header
            assert fits_hdu_list[0].data.dtype == numpy.uint16
            assert fits_hdu_list[0].data.shape == (image_height_pixels, image_width_pixels)
            assert numpy.all(fits_hdu_list[0].data == expected_frame_values[managed_file_original_name]), managed_file_original_name


def run_fits_import_benchmark(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Run the detailed FITS import benchmark across serial, parallel and window cases.

    Args:
        benchmark_scenario_context: Scenario context providing scale, mode and trial metrics.
    """
    benchmark_scale_parameters: dict[str, object] = (
        benchmark_scenario_context.scale_parameter_mapping
    )
    total_frame_count = int(benchmark_scale_parameters["count"])
    image_width_pixels = int(benchmark_scale_parameters["width"])
    image_height_pixels = int(benchmark_scale_parameters["height"])
    benchmark_artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    benchmark_artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="fits-bench-dataset-",
        dir=benchmark_artifact_root,
    ) as dataset_temporary_directory:
        dataset_root_path = Path(dataset_temporary_directory)
        dataset_source_paths, expected_frame_values, input_payload_bytes = _write_fits_datasets(
            dataset_root_path,
            total_frame_count,
            image_width_pixels,
            image_height_pixels,
            benchmark_scenario_context.random_generation_seed,
        )
        source_file_stats_by_name = {
            dataset_source_path.name: (
                dataset_source_path.stat().st_size,
                dataset_source_path.stat().st_mtime_ns,
            )
            for dataset_source_path in dataset_source_paths
        }
        source_path_strings = [str(dataset_source_path) for dataset_source_path in dataset_source_paths]
        for (
            variant_display_label,
            import_media_type,
            conversion_worker_count,
            checkpoint_window_count,
        ) in _build_import_variants(benchmark_scenario_context):
            for trial_round_index in range(
                benchmark_scenario_context.warmup_trial_count
                + benchmark_scenario_context.formal_trial_count
            ):
                is_warmup_round = (
                    trial_round_index < benchmark_scenario_context.warmup_trial_count
                )
                with tempfile.TemporaryDirectory(
                    prefix="fits-bench-run-",
                    dir=benchmark_artifact_root,
                ) as run_temporary_directory:
                    run_root_path = Path(run_temporary_directory)
                    isolated_benchmark_media = create_isolated_media_environment(
                        run_root_path,
                        conversion_worker_count=conversion_worker_count,
                        import_checkpoint_file_count=checkpoint_window_count,
                    )
                    benchmark_database_manager = isolated_benchmark_media.benchmark_database_manager
                    media_runtime_service = isolated_benchmark_media.media_runtime_service
                    benchmark_storage_root = isolated_benchmark_media.benchmark_storage_root
                    benchmark_measurement_trial = benchmark_scenario_context.create_trial_context(
                        variant_display_label,
                        trial_round_index,
                        is_declared_trial_warmup=is_warmup_round,
                        declared_trial_load={
                            "count": total_frame_count,
                            "width": image_width_pixels,
                            "height": image_height_pixels,
                            "media_type": import_media_type,
                            "workers": conversion_worker_count,
                            "checkpoint": checkpoint_window_count,
                            "input_bytes": input_payload_bytes,
                        },
                        declared_trial_database=benchmark_database_manager,
                    )
                    measured_phase_metrics: dict[str, int | float] = {"input_bytes": input_payload_bytes}
                    try:
                        import_media_request = MediaImportInput(
                            media_type=import_media_type,
                            source=HostPathsSource(kind="host_paths", paths=source_path_strings),
                        )

                        def run_fits_import_round(
                            *,
                            trial_round_index: int = trial_round_index,
                            variant_display_label: str = variant_display_label,
                            isolated_benchmark_media=isolated_benchmark_media,
                            measured_phase_metrics: dict[str, int | float] = measured_phase_metrics,
                            import_media_request: MediaImportInput = import_media_request,
                            benchmark_storage_root: Path = benchmark_storage_root,
                            benchmark_measurement_trial=benchmark_measurement_trial,
                        ):
                            """Execute one timed FITS import round with its prepared request.

                            Args:
                                trial_round_index: Zero-based round index used in the idempotency key.
                                variant_display_label: Display label identifying the import variant.
                                isolated_benchmark_media: Isolated media runtime fixture for this round.
                                measured_phase_metrics: Mutable phase timing metrics updated during import.
                                import_media_request: Prepared FITS import request for the round.
                                benchmark_storage_root: Managed storage root inspected after import.
                                benchmark_measurement_trial: Trial context providing profiler and measurement helpers.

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
                                    f"bench-{variant_display_label}-{trial_round_index}",
                                    measured_phase_metrics,
                                    validate_import_plan_callback=partial(
                                        assert_import_plan_total,
                                        expected_plan_total=total_frame_count,
                                    ),
                                )
                            measured_phase_metrics["output_bytes"] = sum(
                                published_fits_path.stat().st_size for published_fits_path in benchmark_storage_root.rglob("*.fits")
                            )
                            return import_completion_receipt

                        def validate_import_receipt(
                            import_completion_receipt,
                            *,
                            benchmark_database_manager=benchmark_database_manager,
                            import_media_type=import_media_type,
                            media_runtime_service=media_runtime_service,
                            benchmark_storage_root=benchmark_storage_root,
                        ) -> None:
                            """Validate the completed FITS import receipt and persisted products.

                            Args:
                                import_completion_receipt: Receipt returned by the timed import operation.
                                benchmark_database_manager: Database manager holding persisted import rows.
                                import_media_type: Imported media type, either image or sequence.
                                media_runtime_service: Media runtime resolving managed file paths.
                                benchmark_storage_root: Managed storage root inspected for FITS products.
                            """
                            assert import_completion_receipt.operation_status_kind == "completed", str(import_completion_receipt)[:800]
                            assert import_completion_receipt.failed_unit_count == 0
                            assert import_completion_receipt.remaining_unit_count == 0
                            assert import_completion_receipt.created_asset_count == (total_frame_count if import_media_type == "image" else 1)
                            if import_media_type == "sequence":
                                assert import_completion_receipt.created_unit_results[0].asset_file_count == total_frame_count
                                assert (
                                    media_runtime_service.asset_record_service.read_asset_detail(
                                        import_completion_receipt.created_unit_results[0].created_asset_identifier
                                    ).asset_file_count
                                    == total_frame_count
                                )
                            else:
                                assert all(created_asset_entry.asset_file_count == 1 for created_asset_entry in import_completion_receipt.created_unit_results)
                            _assert_fits_import_products(
                                benchmark_database_manager,
                                media_runtime_service,
                                benchmark_storage_root,
                                import_media_type=import_media_type,
                                expected_frame_values=expected_frame_values,
                                image_width_pixels=image_width_pixels,
                                image_height_pixels=image_height_pixels,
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
                            run_fits_import_round,
                            validate_record_value_callback=validate_import_receipt,
                            declared_check_record=(
                                f"{variant_display_label}: {total_frame_count} outputs match source pixels, type, order and registration"
                            ),
                            collected_metric_records=measured_phase_metrics,
                        )
                    finally:
                        benchmark_database_manager.close_benchmark_database()


STORAGE_BENCHMARK_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="storage.fits_import",
        scenario_layer_name="storage",
        business_domain_name="media_import",
        scenario_display_title="FITS import: V01-V12",
        scenario_description_text="Independent image versus sequence, serial/parallel conversion, checkpoint windows and detailed SQL/file/wait profiling.",
        scenario_owner_name="tests/performance/storage",
        scenario_entry_file_path="tests/performance/storage/fits_import.py",
        scenario_runner_callback=run_fits_import_benchmark,
        scale_definitions_by_name={
            "smoke": {
                "count": 3,
                "width": 512,
                "height": 384,
                "workers": 4,
                "checkpoint": 64,
                "checkpoints": [1, 3],
            },
            "standard": {
                "count": 100,
                "width": 512,
                "height": 384,
                "workers": 4,
                "checkpoint": 64,
                "checkpoints": [1, 8, 16, 32, 64, 128],
            },
            "large": {
                "count": 1000,
                "width": 6000,
                "height": 4000,
                "workers": 4,
                "checkpoint": 64,
                "checkpoints": [64],
            },
            "stress": {
                "count": 1000,
                "width": 6000,
                "height": 4000,
                "workers": 4,
                "checkpoint": 64,
                "checkpoints": [64],
            },
        },
        search_tag_names=("v01-v12", "fits", "import", "sql", "files", "threads"),
    ),
)
