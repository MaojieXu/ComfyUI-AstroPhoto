"""Asset preview cache, concurrency and handle-release benchmarks."""

from __future__ import annotations

import asyncio
import os
import tempfile
from contextlib import nullcontext
from pathlib import Path

import numpy
from astropy.io import fits
from sqlalchemy import select
from tests.performance.support.async_bridge import BenchmarkEventLoopRunner
from tests.performance.support.media import (
    create_isolated_media_environment,
    run_inline_media_import,
)
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)

from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.assets.preview import AssetPreviewService
from astrophoto.services.media.pixels import PixelFrameBuffer


def begin_benchmark_phase(benchmark_trial_record):
    """Open the outer scenario timing span for one measured benchmark trial.

    Args:
        benchmark_trial_record: Trial context whose optional profiler records the phase.
    """
    return (
        benchmark_trial_record.benchmark_profiler_engine.record_profile_span(
            "scenario.total", declared_span_category="scenario"
        )
        if benchmark_trial_record.benchmark_profiler_engine is not None
        else nullcontext()
    )


def write_source_files(project_root_path: Path, recorded_item_count: int, declared_sources_width_pixels: int, declared_sources_height_pixels: int, declared_sources_seed: int) -> list[Path]:
    """Write deterministic uint16 FITS source files for preview cache benchmarks.

    Args:
        project_root_path: Directory receiving the generated FITS source files.
        recorded_item_count: Number of preview source images to generate.
        declared_sources_width_pixels: Generated image width in pixels.
        declared_sources_height_pixels: Generated image height in pixels.
        declared_sources_seed: Seed for deterministic pixel generation.
    """
    project_root_path.mkdir(parents=True, exist_ok=True)
    random_pixel_generator = numpy.random.default_rng(declared_sources_seed)
    source_file_paths = []
    for item_position_index in range(recorded_item_count):
        artifact_file_path = project_root_path / f"preview_{item_position_index:02d}.fits"
        source_frame_pixels = random_pixel_generator.integers(0, 20_000, (declared_sources_height_pixels, declared_sources_width_pixels), dtype=numpy.uint16)
        fits.writeto(artifact_file_path, source_frame_pixels, overwrite=True)
        source_file_paths.append(artifact_file_path)
    return source_file_paths


def prepare_asset_fixtures(project_root_path: Path, prepared_assets_sources: list[Path]):
    """Import source images into an isolated library and return their identities and file paths.

    Args:
        project_root_path: Temporary trial root hosting the isolated media environment.
        prepared_assets_sources: Generated FITS source paths imported into the library.
    """
    managed_media_bundle = create_isolated_media_environment(project_root_path)
    http_request_payload = MediaImportInput(
        media_type="image",
        source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in prepared_assets_sources]),
    )
    prepared_assets_plan, prepared_assets_receipt, prepared_assets_operation_id = run_inline_media_import(managed_media_bundle, http_request_payload, f"preview-setup-{project_root_path.name}")
    assert prepared_assets_receipt.operation_status_kind == "completed"
    managed_asset_records = []
    with managed_media_bundle.benchmark_database_manager.open_read_session() as prepared_assets_session:
        for prepared_assets_created in prepared_assets_receipt.created_unit_results:
            prepared_assets_detail = managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(
                prepared_assets_created.created_asset_identifier
            )
            managed_file_identifier = prepared_assets_session.scalar(
                select(ManagedFileRecord.managed_file_id)
                .where(ManagedFileRecord.media_asset_id == prepared_assets_detail.asset_record_identifier)
                .order_by(ManagedFileRecord.managed_file_position)
                .limit(1)
            )
            prepared_assets_relative = managed_media_bundle.media_runtime_service.managed_media_paths.build_asset_relative_key(
                "image",
                prepared_assets_detail.asset_display_name,
                prepared_assets_session.scalar(
                    select(ManagedFileRecord.managed_file_stored_filename)
                    .where(ManagedFileRecord.media_asset_id == prepared_assets_detail.asset_record_identifier)
                    .order_by(ManagedFileRecord.managed_file_position)
                    .limit(1)
                ),
            )
            managed_asset_records.append(
                {
                    "asset_id": prepared_assets_detail.asset_record_identifier,
                    "version": prepared_assets_detail.asset_row_version,
                    "file_id": int(managed_file_identifier),
                    "path": managed_media_bundle.media_runtime_service.managed_media_paths.resolve_managed_file_path(prepared_assets_relative),
                }
            )
    return managed_media_bundle, managed_asset_records


def run_preview_service_benchmark(
    execution_context_record: BenchmarkScenarioContext,
) -> None:
    """Measure preview cache misses, hits, switching, coalescing and cancellation.

    Args:
        execution_context_record: Scenario context supplying workload scale, trials and result collection.
    """
    query_parameter_mapping = execution_context_record.scale_parameter_mapping
    recorded_item_count = int(query_parameter_mapping["assets"])
    source_width_pixels = int(query_parameter_mapping["width"])
    source_height_pixels = int(query_parameter_mapping["height"])
    benchmark_artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    benchmark_artifact_root.mkdir(parents=True, exist_ok=True)
    selected_variant_labels = (
        "preview-miss",
        "preview-hit",
        "preview-rapid-switch",
        "preview-concurrent-wait",
        "preview-cancelled",
    )
    if execution_context_record.execution_mode_name == "trace":
        selected_variant_labels = ("preview-concurrent-wait",)
    with tempfile.TemporaryDirectory(prefix="preview-dataset-", dir=benchmark_artifact_root) as temporary_directory_path:
        source_file_paths = write_source_files(
            Path(temporary_directory_path),
            recorded_item_count,
            source_width_pixels,
            source_height_pixels,
            execution_context_record.random_generation_seed,
        )
        for variant_label_text in selected_variant_labels:
            for item_position_index in range(
                execution_context_record.warmup_trial_count
                + execution_context_record.formal_trial_count
            ):
                is_warmup_round = (
                    item_position_index < execution_context_record.warmup_trial_count
                )
                with tempfile.TemporaryDirectory(prefix="preview-run-", dir=benchmark_artifact_root) as trial_directory_path:
                    project_root_path = Path(trial_directory_path)
                    managed_media_bundle, managed_asset_records = prepare_asset_fixtures(project_root_path, source_file_paths)
                    event_loop_bridge = BenchmarkEventLoopRunner()
                    try:
                        domain_service_instance = AssetPreviewService(
                            managed_media_bundle.benchmark_database_manager,
                            managed_media_bundle.media_runtime_service.managed_media_paths,
                            RuntimePreviewSettings(),
                        )
                        benchmark_trial_record = execution_context_record.create_trial_context(
                            variant_label_text,
                            item_position_index,
                            is_declared_trial_warmup=is_warmup_round,
                            declared_trial_load={"assets": recorded_item_count, "width": source_width_pixels, "height": source_height_pixels},
                            declared_trial_database=managed_media_bundle.benchmark_database_manager,
                        )
                        measured_phase_timings: dict[str, int | float] = {}
                        if variant_label_text == "preview-hit":
                            event_loop_bridge.run_coroutine_to_completion(
                                domain_service_instance.load_asset_preview(
                                    managed_asset_records[0]["asset_id"],
                                    managed_asset_records[0]["version"],
                                    managed_asset_records[0]["file_id"],
                                )
                            )
                        if variant_label_text == "preview-miss":
                            domain_service_instance = AssetPreviewService(
                                managed_media_bundle.benchmark_database_manager,
                                managed_media_bundle.media_runtime_service.managed_media_paths,
                                RuntimePreviewSettings(),
                            )

                        def record_cache_observation(*, declared_cache_phases=measured_phase_timings, domain_service_instance=domain_service_instance) -> None:
                            """Record cache observations for the selected preview case.

                            Args:
                                declared_cache_phases: Phase-metric mapping receiving cache item and byte counts.
                                domain_service_instance: Preview service whose in-memory cache is inspected.
                            """
                            declared_cache_phases["cache_items"] = len(domain_service_instance._frame_cache_by_identity)
                            declared_cache_phases["cache_bytes"] = domain_service_instance._cached_payload_byte_count

                        def run_preview_operation(*, managed_asset_records=managed_asset_records, declared_operation_bridge=event_loop_bridge, declared_operation_label=variant_label_text, declared_operation_phases=measured_phase_timings, domain_service_instance=domain_service_instance, benchmark_trial_record=benchmark_trial_record):
                            """Run the node preview operation with the current case's inputs.

                            Args:
                                managed_asset_records: Seeded asset identities, versions, files and paths.
                                declared_operation_bridge: Event-loop bridge executing async preview calls.
                                declared_operation_label: Preview-cache variant being measured.
                                declared_operation_phases: Phase-metric mapping receiving returned byte counts.
                                domain_service_instance: Production preview service under measurement.
                                benchmark_trial_record: Trial context recording scenario timing.
                            """
                            with begin_benchmark_phase(benchmark_trial_record):
                                if declared_operation_label in {"preview-miss", "preview-hit"}:
                                    preview_frame_buffer = declared_operation_bridge.run_coroutine_to_completion(
                                        domain_service_instance.load_asset_preview(
                                            managed_asset_records[0]["asset_id"],
                                            managed_asset_records[0]["version"],
                                            managed_asset_records[0]["file_id"],
                                        )
                                    )
                                    declared_operation_phases["returned_bytes"] = len(preview_frame_buffer.packed_pixel_bytes)
                                    record_cache_observation()
                                    return preview_frame_buffer
                                if declared_operation_label == "preview-rapid-switch":
                                    preview_asset_indices = [0, 1, 2, 0, 1, 2][: max(6, recorded_item_count)]
                                    preview_frame_buffers = [
                                        declared_operation_bridge.run_coroutine_to_completion(
                                            domain_service_instance.load_asset_preview(
                                                managed_asset_records[preview_asset_index % len(managed_asset_records)]["asset_id"],
                                                managed_asset_records[preview_asset_index % len(managed_asset_records)]["version"],
                                                managed_asset_records[preview_asset_index % len(managed_asset_records)]["file_id"],
                                            )
                                        )
                                        for preview_asset_index in preview_asset_indices
                                    ]
                                    declared_operation_phases["returned_bytes"] = sum(len(preview_frame_buffer.packed_pixel_bytes) for preview_frame_buffer in preview_frame_buffers)
                                    record_cache_observation()
                                    return preview_frame_buffers
                                if declared_operation_label == "preview-cancelled":

                                    async def run_cancelled_preview(*, managed_asset_records=managed_asset_records, domain_service_instance=domain_service_instance):
                                        """Exercise cancellation within the active preview request.

                                        Args:
                                            managed_asset_records: Seeded asset identities, versions, files and paths.
                                            domain_service_instance: Production preview service processing the request.
                                        """
                                        try:
                                            await domain_service_instance.load_asset_preview(
                                                managed_asset_records[0]["asset_id"],
                                                managed_asset_records[0]["version"],
                                                managed_asset_records[0]["file_id"],
                                                request_connection_predicate=lambda: False,
                                            )
                                        except asyncio.CancelledError:
                                            return "cancelled"
                                        return "completed"

                                    preview_cancellation_status = declared_operation_bridge.run_coroutine_to_completion(run_cancelled_preview())
                                    record_cache_observation()
                                    return preview_cancellation_status

                                async def run_concurrent_previews(*, managed_asset_records=managed_asset_records, domain_service_instance=domain_service_instance):
                                    """Run the preview request under concurrent load."""
                                    return await asyncio.gather(
                                        *(
                                            domain_service_instance.load_asset_preview(
                                                managed_asset_records[0]["asset_id"],
                                                managed_asset_records[0]["version"],
                                                managed_asset_records[0]["file_id"],
                                            )
                                            for _ in range(8)
                                        )
                                    )

                                concurrent_frame_buffers = declared_operation_bridge.run_coroutine_to_completion(run_concurrent_previews())
                                declared_operation_phases["returned_bytes"] = sum(len(preview_frame_buffer.packed_pixel_bytes) for preview_frame_buffer in concurrent_frame_buffers)
                                record_cache_observation()
                                return concurrent_frame_buffers

                        def validate_preview_result(preview_operation_result, *, managed_asset_records=managed_asset_records, declared_label_record=variant_label_text, domain_service_instance=domain_service_instance) -> None:
                            """Check the expected node preview outcome for this iteration.

                            Args:
                                preview_operation_result: Returned pixel frame buffers or cancellation sentinel.
                                managed_asset_records: Seeded asset identities, versions, files and paths.
                                declared_label_record: Preview-cache variant whose expected result is asserted.
                                domain_service_instance: Production preview service whose cache bounds are verified.
                            """
                            if isinstance(preview_operation_result, str):
                                assert preview_operation_result == "cancelled" and not domain_service_instance._frame_cache_by_identity
                            else:
                                returned_pixel_frames = [preview_operation_result] if isinstance(preview_operation_result, PixelFrameBuffer) else preview_operation_result
                                assert returned_pixel_frames and all(
                                    len(decoded_pixel_frame.packed_pixel_bytes) == decoded_pixel_frame.image_width_pixels * decoded_pixel_frame.image_height_pixels * decoded_pixel_frame.image_channel_count > 0
                                    for decoded_pixel_frame in returned_pixel_frames
                                )
                                if declared_label_record == "preview-concurrent-wait":
                                    assert all(preview_frame_buffer == preview_operation_result[0] for preview_frame_buffer in preview_operation_result)
                            assert domain_service_instance._cached_payload_byte_count <= domain_service_instance.preview_runtime_settings.preview_cache_capacity_bytes
                            if managed_asset_records:
                                artifact_file_path = managed_asset_records[0]["path"]
                                probe_file_path = artifact_file_path.with_suffix(".probe")
                                os.replace(artifact_file_path, probe_file_path)
                                os.replace(probe_file_path, artifact_file_path)

                        benchmark_trial_record.measure_operation_call(
                            run_preview_operation,
                            validate_record_value_callback=validate_preview_result,
                            declared_check_record=f"{variant_label_text}: preview bytes, cache bounds and file-handle release",
                            collected_metric_records=measured_phase_timings,
                        )
                    finally:
                        event_loop_bridge.close_event_loop()
                        managed_media_bundle.close_isolated_environment()


WORKFLOW_PREVIEW_SERVICE_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="workflow.preview_service",
        scenario_layer_name="workflow",
        business_domain_name="asset_preview",
        scenario_display_title="Preview miss, cache hit, rapid switching and concurrent wait",
        scenario_description_text="Real AssetPreviewService decoding cache, coalesced concurrent misses and verified handle release.",
        scenario_owner_name="tests/performance/workflow",
        scenario_entry_file_path="tests/performance/workflow/preview_service.py",
        scenario_runner_callback=run_preview_service_benchmark,
        scale_definitions_by_name={
            "smoke": {"assets": 3, "width": 128, "height": 128},
            "standard": {"assets": 3, "width": 512, "height": 512},
            "large": {"assets": 3, "width": 2048, "height": 2048},
        },
        search_tag_names=("preview", "cache", "async", "v20"),
    ),
)
