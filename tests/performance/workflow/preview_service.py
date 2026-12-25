"""Asset preview cache, concurrency and handle-release benchmarks."""

from __future__ import annotations

import asyncio
import os
import tempfile
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.io import fits
from sqlalchemy import select
from tests.performance.support.async_bridge import BenchmarkEventLoopRunner
from tests.performance.support.media import create_media, import_inline
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.assets.preview import AssetPreviewService
from astrophoto.services.media.pixels import PixelFrameBuffer


def begin_benchmark_phase(benchmark_trial_record):
    """Begin benchmark phase.

    Args:
        benchmark_trial_record: Value supplied as benchmark trial record.
    """
    return benchmark_trial_record.profiler.span("scenario.total", declared_span_category="scenario") if benchmark_trial_record.profiler is not None else nullcontext()


def write_source_files(project_root_path: Path, recorded_item_count: int, declared_sources_width_pixels: int, declared_sources_height_pixels: int, declared_sources_seed: int) -> list[Path]:
    """Write source files.

    Args:
        project_root_path: Value supplied as project root path.
        recorded_item_count: Value supplied as recorded item count.
        declared_sources_width_pixels: Value supplied as declared sources width pixels.
        declared_sources_height_pixels: Value supplied as declared sources height pixels.
        declared_sources_seed: Value supplied as declared sources seed.
    """
    project_root_path.mkdir(parents=True, exist_ok=True)
    sources_rng_record = np.random.default_rng(declared_sources_seed)
    sources_paths_record_values = []
    for item_position_index in range(recorded_item_count):
        artifact_file_path = project_root_path / f"preview_{item_position_index:02d}.fits"
        sources_pixels_record = sources_rng_record.integers(0, 20_000, (declared_sources_height_pixels, declared_sources_width_pixels), dtype=np.uint16)
        fits.writeto(artifact_file_path, sources_pixels_record, overwrite=True)
        sources_paths_record_values.append(artifact_file_path)
    return sources_paths_record_values


def prepare_asset_fixtures(project_root_path: Path, prepared_assets_sources: list[Path]):
    """Prepare asset fixtures.

    Args:
        project_root_path: Value supplied as project root path.
        prepared_assets_sources: Value supplied as prepared assets sources.
    """
    managed_media_bundle = create_media(project_root_path)
    http_request_payload = MediaImportInput(
        media_type="image",
        source=HostPathsSource(kind="host_paths", paths=[str(artifact_file_path) for artifact_file_path in prepared_assets_sources]),
    )
    prepared_assets_plan, prepared_assets_receipt, prepared_assets_operation_id = import_inline(managed_media_bundle, http_request_payload, f"preview-setup-{project_root_path.name}")
    assert prepared_assets_receipt.status == "completed"
    managed_asset_records = []
    with managed_media_bundle.database.open_read_session() as prepared_assets_session:
        for prepared_assets_created in prepared_assets_receipt.created:
            prepared_assets_detail = managed_media_bundle.runtime.asset_record_service.read_asset_detail(prepared_assets_created.asset_id)
            managed_file_identifier = prepared_assets_session.scalar(
                select(ManagedFileRecord.managed_file_id)
                .where(ManagedFileRecord.media_asset_id == prepared_assets_detail.id)
                .order_by(ManagedFileRecord.managed_file_position)
                .limit(1)
            )
            prepared_assets_relative = managed_media_bundle.runtime.managed_media_paths.build_asset_relative_key(
                "image",
                prepared_assets_detail.name,
                prepared_assets_session.scalar(
                    select(ManagedFileRecord.managed_file_stored_filename)
                    .where(ManagedFileRecord.media_asset_id == prepared_assets_detail.id)
                    .order_by(ManagedFileRecord.managed_file_position)
                    .limit(1)
                ),
            )
            managed_asset_records.append(
                {
                    "asset_id": prepared_assets_detail.id,
                    "version": prepared_assets_detail.row_version,
                    "file_id": int(managed_file_identifier),
                    "path": managed_media_bundle.runtime.managed_media_paths.resolve_managed_file_path(prepared_assets_relative),
                }
            )
    return managed_media_bundle, managed_asset_records


def run_preview_service_benchmark(execution_context_record: ScenarioContext) -> None:
    """Run preview service benchmark.

    Args:
        execution_context_record: Value supplied as execution context record.
    """
    query_parameter_mapping = execution_context_record.scale_parameters
    recorded_item_count = int(query_parameter_mapping["assets"])
    width_record_value = int(query_parameter_mapping["width"])
    height_record_value = int(query_parameter_mapping["height"])
    artifact_root_record = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_record.mkdir(parents=True, exist_ok=True)
    variants_record_value = ("preview-miss", "preview-hit", "preview-rapid-switch", "preview-concurrent-wait", "preview-cancelled")
    if execution_context_record.mode == "trace":
        variants_record_value = ("preview-concurrent-wait",)
    with tempfile.TemporaryDirectory(prefix="preview-dataset-", dir=artifact_root_record) as temporary_record_value:
        sources_record_value = write_source_files(Path(temporary_record_value), recorded_item_count, width_record_value, height_record_value, execution_context_record.seed)
        for label_record_value in variants_record_value:
            for item_position_index in range(execution_context_record.warmup + execution_context_record.runs):
                is_warmup_record_value = item_position_index < execution_context_record.warmup
                with tempfile.TemporaryDirectory(prefix="preview-run-", dir=artifact_root_record) as run_temporary_record:
                    project_root_path = Path(run_temporary_record)
                    managed_media_bundle, managed_asset_records = prepare_asset_fixtures(project_root_path, sources_record_value)
                    bridge_record_value = BenchmarkEventLoopRunner()
                    try:
                        domain_service_instance = AssetPreviewService(managed_media_bundle.database, managed_media_bundle.runtime.managed_media_paths, RuntimePreviewSettings())
                        benchmark_trial_record = execution_context_record.trial(
                            label_record_value,
                            item_position_index,
                            is_declared_trial_warmup=is_warmup_record_value,
                            declared_trial_load={"assets": recorded_item_count, "width": width_record_value, "height": height_record_value},
                            declared_trial_database=managed_media_bundle.database,
                        )
                        phases_record_value: dict[str, int | float] = {}
                        if label_record_value == "preview-hit":
                            bridge_record_value.run_coroutine_to_completion(
                                domain_service_instance.load_asset_preview(
                                    managed_asset_records[0]["asset_id"],
                                    managed_asset_records[0]["version"],
                                    managed_asset_records[0]["file_id"],
                                )
                            )
                        if label_record_value == "preview-miss":
                            domain_service_instance = AssetPreviewService(managed_media_bundle.database, managed_media_bundle.runtime.managed_media_paths, RuntimePreviewSettings())

                        def record_cache_observation(*, declared_cache_phases=phases_record_value, domain_service_instance=domain_service_instance) -> None:
                            """Record cache observations for the selected preview case.

                            Args:
                                declared_cache_phases: Value supplied as declared cache phases.
                                domain_service_instance: Value supplied as domain service instance.
                            """
                            declared_cache_phases["cache_items"] = len(domain_service_instance._frame_cache_by_identity)
                            declared_cache_phases["cache_bytes"] = domain_service_instance._cached_payload_byte_count

                        def run_preview_operation(*, managed_asset_records=managed_asset_records, declared_operation_bridge=bridge_record_value, declared_operation_label=label_record_value, declared_operation_phases=phases_record_value, domain_service_instance=domain_service_instance, benchmark_trial_record=benchmark_trial_record):
                            """Run the node preview operation with the current case's inputs.

                            Args:
                                managed_asset_records: Value supplied as managed asset records.
                                declared_operation_bridge: Value supplied as declared operation bridge.
                                declared_operation_label: Value supplied as declared operation label.
                                declared_operation_phases: Value supplied as declared operation phases.
                                domain_service_instance: Value supplied as domain service instance.
                                benchmark_trial_record: Value supplied as benchmark trial record.
                            """
                            with begin_benchmark_phase(benchmark_trial_record):
                                if declared_operation_label in {"preview-miss", "preview-hit"}:
                                    artifact_output_path = declared_operation_bridge.run_coroutine_to_completion(
                                        domain_service_instance.load_asset_preview(
                                            managed_asset_records[0]["asset_id"],
                                            managed_asset_records[0]["version"],
                                            managed_asset_records[0]["file_id"],
                                        )
                                    )
                                    declared_operation_phases["returned_bytes"] = len(artifact_output_path.packed_pixel_bytes)
                                    record_cache_observation()
                                    return artifact_output_path
                                if declared_operation_label == "preview-rapid-switch":
                                    operation_order_record = [0, 1, 2, 0, 1, 2][: max(6, recorded_item_count)]
                                    artifact_output_paths = [
                                        declared_operation_bridge.run_coroutine_to_completion(
                                            domain_service_instance.load_asset_preview(
                                                managed_asset_records[operation_position_record % len(managed_asset_records)]["asset_id"],
                                                managed_asset_records[operation_position_record % len(managed_asset_records)]["version"],
                                                managed_asset_records[operation_position_record % len(managed_asset_records)]["file_id"],
                                            )
                                        )
                                        for operation_position_record in operation_order_record
                                    ]
                                    declared_operation_phases["returned_bytes"] = sum(len(recorded_entry_measurement.packed_pixel_bytes) for recorded_entry_measurement in artifact_output_paths)
                                    record_cache_observation()
                                    return artifact_output_paths
                                if declared_operation_label == "preview-cancelled":

                                    async def run_cancelled_preview(*, managed_asset_records=managed_asset_records, domain_service_instance=domain_service_instance):
                                        """Exercise cancellation within the active preview request.

                                        Args:
                                            managed_asset_records: Value supplied as managed asset records.
                                            domain_service_instance: Value supplied as domain service instance.
                                        """
                                        try:
                                            await domain_service_instance.load_asset_preview(
                                                managed_asset_records[0]["asset_id"],
                                                managed_asset_records[0]["version"],
                                                managed_asset_records[0]["file_id"],
                                                is_request_connected=lambda: False,
                                            )
                                        except asyncio.CancelledError:
                                            return "cancelled"
                                        return "completed"

                                    operation_result_record = declared_operation_bridge.run_coroutine_to_completion(run_cancelled_preview())
                                    record_cache_observation()
                                    return operation_result_record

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

                                artifact_output_paths = declared_operation_bridge.run_coroutine_to_completion(run_concurrent_previews())
                                declared_operation_phases["returned_bytes"] = sum(len(recorded_entry_measurement.packed_pixel_bytes) for recorded_entry_measurement in artifact_output_paths)
                                record_cache_observation()
                                return artifact_output_paths

                        def validate_preview_result(artifact_output_paths, *, managed_asset_records=managed_asset_records, declared_label_record=label_record_value, domain_service_instance=domain_service_instance) -> None:
                            """Check the expected node preview outcome for this iteration.

                            Args:
                                artifact_output_paths: Value supplied as artifact output paths.
                                managed_asset_records: Value supplied as managed asset records.
                                declared_label_record: Value supplied as declared label record.
                                domain_service_instance: Value supplied as domain service instance.
                            """
                            if isinstance(artifact_output_paths, str):
                                assert artifact_output_paths == "cancelled" and not domain_service_instance._frame_cache_by_identity
                            else:
                                frames_record_value = [artifact_output_paths] if isinstance(artifact_output_paths, PixelFrameBuffer) else artifact_output_paths
                                assert frames_record_value and all(
                                    len(fixture_record_value.packed_pixel_bytes) == fixture_record_value.image_width_pixels * fixture_record_value.image_height_pixels * fixture_record_value.image_channel_count > 0
                                    for fixture_record_value in frames_record_value
                                )
                                if declared_label_record == "preview-concurrent-wait":
                                    assert all(artifact_output_path == artifact_output_paths[0] for artifact_output_path in artifact_output_paths)
                            assert domain_service_instance._cached_payload_byte_count <= domain_service_instance.preview_runtime_settings.preview_cache_capacity_bytes
                            if managed_asset_records:
                                artifact_file_path = managed_asset_records[0]["path"]
                                moved_record_value = artifact_file_path.with_suffix(".probe")
                                os.replace(artifact_file_path, moved_record_value)
                                os.replace(moved_record_value, artifact_file_path)

                        benchmark_trial_record.measure(
                            run_preview_operation,
                            validate_record_value_callback=validate_preview_result,
                            declared_check_record=f"{label_record_value}: preview bytes, cache bounds and file-handle release",
                            collected_metric_records=phases_record_value,
                        )
                    finally:
                        bridge_record_value.close_event_loop()
                        managed_media_bundle.close()


SCENARIOS = (
    Scenario(
        id="workflow.preview_service",
        layer="workflow",
        business="asset_preview",
        title="Preview miss, cache hit, rapid switching and concurrent wait",
        description="Real AssetPreviewService decoding cache, coalesced concurrent misses and verified handle release.",
        owner="tests/performance/workflow",
        entry="tests/performance/workflow/preview_service.py",
        runner=run_preview_service_benchmark,
        scales={
            "smoke": {"assets": 3, "width": 128, "height": 128},
            "standard": {"assets": 3, "width": 512, "height": 512},
            "large": {"assets": 3, "width": 2048, "height": 2048},
        },
        tags=("preview", "cache", "async", "v20"),
    ),
)
