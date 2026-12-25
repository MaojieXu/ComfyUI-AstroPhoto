"""Production media rename and missing-file replacement benchmarks."""

from __future__ import annotations

import tempfile
from contextlib import nullcontext
from pathlib import Path
from threading import Event

import numpy
from astropy.io import fits
from tests.performance.support.media import (
    IsolatedMediaEnvironment,
    create_isolated_media_environment,
    run_inline_media_import,
)
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)

from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.assets import AssetMetadataPatchInput
from astrophoto.schemas.media import AssetRepairInput, HostPathsSource, MediaImportInput
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.repair import restore_managed_media_file
from astrophoto.services.media.runner import MediaOperationControlState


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


def write_fits_fixture(artifact_file_path: Path, recorded_measurement_value: int, declared_fits_width_pixels: int = 128, declared_fits_height_pixels: int = 128) -> None:
    """Write one constant-value uint16 FITS fixture for a repair benchmark case.

    Args:
        artifact_file_path: Destination FITS file path.
        recorded_measurement_value: Pixel value written into every image sample.
        declared_fits_width_pixels: Generated image width in pixels.
        declared_fits_height_pixels: Generated image height in pixels.
    """
    fits.writeto(
        artifact_file_path,
        numpy.full(
            (declared_fits_height_pixels, declared_fits_width_pixels),
            recorded_measurement_value,
            dtype=numpy.uint16,
        ),
        overwrite=True,
    )


def import_single_asset(project_root_path: Path, fixture_source_path: Path, managed_media_bundle: IsolatedMediaEnvironment, lookup_key_name: str) -> tuple[int, int, int, str]:
    """Import one fixture image and return its asset, version, file identifier and stored name.

    Args:
        project_root_path: Temporary trial root hosting the isolated library.
        fixture_source_path: FITS source file imported into the benchmark library.
        managed_media_bundle: Isolated media environment owning the database and runtime service.
        lookup_key_name: Idempotency key assigned to the inline import operation.
    """
    http_request_payload = MediaImportInput(
        media_type="image",
        source=HostPathsSource(kind="host_paths", paths=[str(fixture_source_path)]),
    )
    one_plan_record, one_receipt_record, one_operation_id = run_inline_media_import(managed_media_bundle, http_request_payload, lookup_key_name)
    assert one_receipt_record.operation_status_kind == "completed" and one_receipt_record.created_asset_count == 1
    managed_asset_record = managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(
        one_receipt_record.created_unit_results[0].created_asset_identifier
    )
    with managed_media_bundle.benchmark_database_manager.open_read_session() as one_session_record:
        artifact_file_path = one_session_record.query(ManagedFileRecord).filter(
            ManagedFileRecord.media_asset_id == managed_asset_record.asset_record_identifier
        ).one()
        return (
            managed_asset_record.asset_record_identifier,
            managed_asset_record.asset_row_version,
            artifact_file_path.managed_file_id,
            artifact_file_path.managed_file_stored_filename,
        )


def run_media_repair_benchmark(
    execution_context_record: BenchmarkScenarioContext,
) -> None:
    """Measure asset directory rename and missing-file repair against production services.

    Args:
        execution_context_record: Scenario context supplying scale, trials and result collection.
    """
    artifact_root_record = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_record.mkdir(parents=True, exist_ok=True)
    selected_variant_labels = ("asset-rename", "repair-missing-file")
    if execution_context_record.execution_mode_name == "trace":
        selected_variant_labels = ("repair-missing-file",)
    for variant_label_text in selected_variant_labels:
        for item_position_index in range(
            execution_context_record.warmup_trial_count
            + execution_context_record.formal_trial_count
        ):
            is_warmup_round = (
                item_position_index < execution_context_record.warmup_trial_count
            )
            with tempfile.TemporaryDirectory(prefix="repair-bench-", dir=artifact_root_record) as temporary_directory_path:
                project_root_path = Path(temporary_directory_path)
                fixture_source_path = project_root_path / "source.fits"
                write_fits_fixture(fixture_source_path, 1000 + item_position_index)
                managed_media_bundle = create_isolated_media_environment(
                    project_root_path / "run"
                )
                try:
                    asset_id_record, asset_row_version, managed_file_identifier, stored_filename_record = import_single_asset(
                        project_root_path,
                        fixture_source_path,
                        managed_media_bundle,
                        f"media-repair-setup-{item_position_index}",
                    )
                    benchmark_trial_record = execution_context_record.create_trial_context(
                        variant_label_text,
                        item_position_index,
                        is_declared_trial_warmup=is_warmup_round,
                        declared_trial_load={"operation": variant_label_text, "width": 128, "height": 128},
                        declared_trial_database=managed_media_bundle.benchmark_database_manager,
                    )
                    measured_phase_timings: dict[str, int | float] = {}
                    if variant_label_text == "asset-rename":
                        new_name_record = f"Renamed {item_position_index} {fixture_source_path.stem}"
                        old_directory_record = managed_media_bundle.media_runtime_service.managed_media_paths.resolve_asset_directory(
                            "image", managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(asset_id_record).asset_display_name
                        )
                        new_directory_record = managed_media_bundle.media_runtime_service.managed_media_paths.resolve_asset_directory("image", new_name_record)

                        def run_repair_operation(*, operation_asset_id=asset_id_record, managed_media_bundle=managed_media_bundle, measurement_new_name=new_name_record, benchmark_trial_record=benchmark_trial_record, declared_operation_version=asset_row_version):
                            """Run the media repair operation with the current case's inputs.

                            Args:
                                operation_asset_id: Asset whose registered directory is renamed.
                                managed_media_bundle: Isolated environment providing the runtime service.
                                measurement_new_name: New display name assigned to the asset.
                                benchmark_trial_record: Trial context recording scenario timing.
                                declared_operation_version: Expected asset row version for optimistic locking.
                            """
                            with begin_benchmark_phase(benchmark_trial_record):
                                return managed_media_bundle.media_runtime_service.asset_record_service.update_asset_details(
                                    operation_asset_id,
                                    AssetMetadataPatchInput(expected_version=declared_operation_version, name=measurement_new_name),
                                ).confirmed_write_result

                        def validate_repair_result(
                            operation_result_record,
                            *,
                            declared_asset_id=asset_id_record,
                            item_position_index=item_position_index,
                            measurement_new_directory=new_directory_record,
                            measurement_new_name=new_name_record,
                            measurement_old_directory=old_directory_record,
                            measurement_stored_filename=stored_filename_record,
                        ) -> None:
                            """Check the expected media repair outcome for this iteration.

                            Args:
                                operation_result_record: Updated asset detail returned by the rename service.
                                declared_asset_id: Identifier expected to remain bound to the renamed asset.
                                item_position_index: Trial index used to derive deterministic fixture pixels.
                                measurement_new_directory: New managed directory expected after the rename.
                                measurement_new_name: New asset display name expected in the result.
                                measurement_old_directory: Previous directory that must no longer exist.
                                measurement_stored_filename: Registered filename expected inside the new directory.
                            """
                            assert operation_result_record.asset_display_name == measurement_new_name and operation_result_record.asset_record_identifier == declared_asset_id
                            assert measurement_new_directory.is_dir() and not measurement_old_directory.exists()
                            managed_file_records = list(measurement_new_directory.iterdir())
                            assert [recorded_entry_measurement.name for recorded_entry_measurement in managed_file_records] == [measurement_stored_filename]
                            with fits.open(managed_file_records[0], memmap=False) as opened_fits_hdus:
                                assert numpy.all(opened_fits_hdus[0].data == 1000 + item_position_index)

                        benchmark_trial_record.measure_operation_call(
                            run_repair_operation,
                            validate_record_value_callback=validate_repair_result,
                            declared_check_record="asset rename moves the registered directory without changing pixels",
                            collected_metric_records=measured_phase_timings,
                        )
                    else:
                        managed_path_record = managed_media_bundle.media_runtime_service.managed_media_paths.resolve_managed_file_path(
                            managed_media_bundle.media_runtime_service.managed_media_paths.build_asset_relative_key(
                                "image",
                                managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(asset_id_record).asset_display_name,
                                stored_filename_record,
                            )
                        )
                        managed_path_record.unlink()
                        replacement_file_path = project_root_path / "replacement.fits"
                        write_fits_fixture(replacement_file_path, 9000 + item_position_index)

                        def run_repair_operation(
                            *,
                            operation_asset_id=asset_id_record,
                            managed_file_identifier=managed_file_identifier,
                            item_position_index=item_position_index,
                            managed_media_bundle=managed_media_bundle,
                            declared_replacement_file_path=replacement_file_path,
                            benchmark_trial_record=benchmark_trial_record,
                            declared_operation_version=asset_row_version,
                        ):
                            """Run the media repair operation with the current case's inputs.

                            Args:
                                operation_asset_id: Asset owning the missing managed file.
                                managed_file_identifier: Missing managed file restored by the repair.
                                item_position_index: Trial index used for deterministic idempotency and pixels.
                                managed_media_bundle: Isolated environment providing the runtime service.
                                declared_replacement_file_path: Replacement FITS file supplied to the repair.
                                benchmark_trial_record: Trial context recording scenario timing.
                                declared_operation_version: Expected asset row version for optimistic locking.
                            """
                            with begin_benchmark_phase(benchmark_trial_record):
                                operation_preview_result = restore_managed_media_file(
                                    managed_media_bundle.media_runtime_service,
                                    operation_asset_id,
                                    managed_file_identifier,
                                    AssetRepairInput(
                                        expected_version=declared_operation_version,
                                        source=HostPathsSource(kind="host_paths", paths=[str(declared_replacement_file_path)]),
                                        idempotency_key=f"repair-{item_position_index}",
                                    ),
                                    operation_caller_scope="workbench",
                                )
                                assert operation_preview_result.repair_confirmation_token
                                operation_accepted_record = restore_managed_media_file(
                                    managed_media_bundle.media_runtime_service,
                                    operation_asset_id,
                                    managed_file_identifier,
                                    AssetRepairInput(
                                        expected_version=declared_operation_version,
                                        source=HostPathsSource(kind="host_paths", paths=[str(declared_replacement_file_path)]),
                                        idempotency_key=f"repair-{item_position_index}",
                                        confirmation=operation_preview_result.repair_confirmation_token,
                                    ),
                                    operation_caller_scope="workbench",
                                )
                                managed_media_bundle.inline_media_runner.queued_media_operations[
                                    operation_accepted_record.media_operation_identifier
                                ](MediaOperationControlState(Event(), Event()))
                                return read_operation_detail(
                                    managed_media_bundle.media_runtime_service,
                                    operation_accepted_record.media_operation_identifier,
                                )

                        def validate_repair_result(
                            declared_detail_record,
                            *,
                            declared_asset_id=asset_id_record,
                            item_position_index=item_position_index,
                            declared_managed_path=managed_path_record,
                            managed_media_bundle=managed_media_bundle,
                            declared_version_record=asset_row_version,
                        ) -> None:
                            """Check the expected media repair outcome for this iteration.

                            Args:
                                declared_detail_record: Completed operation detail with repair result.
                                declared_asset_id: Asset expected to advance by one row version.
                                item_position_index: Trial index used for deterministic replacement pixels.
                                declared_managed_path: Restored managed file path whose pixels are verified.
                                managed_media_bundle: Isolated environment providing the asset service.
                                declared_version_record: Asset row version observed before the repair.
                            """
                            assert (
                                declared_detail_record.operation_status_kind == "completed"
                                and not declared_detail_record.is_cleanup_pending
                            ), declared_detail_record
                            assert (
                                declared_detail_record.operation_result_payload
                                and declared_detail_record.operation_result_payload.get("repaired") is True
                            ), declared_detail_record
                            assert managed_media_bundle.media_runtime_service.asset_record_service.read_asset_detail(declared_asset_id).asset_row_version == declared_version_record + 1
                            with fits.open(declared_managed_path, memmap=False) as opened_fits_hdus:
                                assert numpy.all(opened_fits_hdus[0].data == 9000 + item_position_index)

                        benchmark_trial_record.measure_operation_call(
                            run_repair_operation,
                            validate_record_value_callback=validate_repair_result,
                            declared_check_record="missing file replacement binds the original asset and records repair",
                            collected_metric_records=measured_phase_timings,
                        )
                finally:
                    managed_media_bundle.close_isolated_environment()


WORKFLOW_MEDIA_REPAIR_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="workflow.media_repair",
        scenario_layer_name="workflow",
        business_domain_name="media_management",
        scenario_display_title="Asset rename and missing-file repair",
        scenario_description_text="Production directory rename and repair preview/confirmation/worker flow with file and database verification.",
        scenario_owner_name="tests/performance/workflow",
        scenario_entry_file_path="tests/performance/workflow/media_repair.py",
        scenario_runner_callback=run_media_repair_benchmark,
        scale_definitions_by_name={"smoke": {}, "standard": {}},
        search_tag_names=("repair", "rename", "reassociate", "v16"),
    ),
)
