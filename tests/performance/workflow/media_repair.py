"""Production media rename and missing-file replacement benchmarks."""

from __future__ import annotations

import tempfile
from contextlib import nullcontext
from pathlib import Path
from threading import Event

import numpy as np
from astropy.io import fits
from tests.performance.support.media import IsolatedMedia, create_media, import_inline
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.assets import AssetPatch
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RepairInput
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.repair import restore_managed_media_file
from astrophoto.services.media.runner import MediaOperationControlState


def begin_benchmark_phase(benchmark_trial_record):
    """Begin benchmark phase.

    Args:
        benchmark_trial_record: Value supplied as benchmark trial record.
    """
    return benchmark_trial_record.profiler.span("scenario.total", declared_span_category="scenario") if benchmark_trial_record.profiler is not None else nullcontext()


def write_fits_fixture(artifact_file_path: Path, recorded_measurement_value: int, declared_fits_width_pixels: int = 128, declared_fits_height_pixels: int = 128) -> None:
    """Write FITS fixture.

    Args:
        artifact_file_path: Value supplied as artifact file path.
        recorded_measurement_value: Value supplied as recorded measurement value.
        declared_fits_width_pixels: Value supplied as declared FITS width pixels.
        declared_fits_height_pixels: Value supplied as declared FITS height pixels.
    """
    fits.writeto(artifact_file_path, np.full((declared_fits_height_pixels, declared_fits_width_pixels), recorded_measurement_value, dtype=np.uint16), overwrite=True)


def import_single_asset(project_root_path: Path, fixture_source_path: Path, managed_media_bundle: IsolatedMedia, lookup_key_name: str) -> tuple[int, int, int, str]:
    """Import single asset.

    Args:
        project_root_path: Value supplied as project root path.
        fixture_source_path: Value supplied as fixture source path.
        managed_media_bundle: Value supplied as managed media bundle.
        lookup_key_name: Value supplied as lookup key name.
    """
    http_request_payload = MediaImportInput(
        media_type="image",
        source=HostPathsSource(kind="host_paths", paths=[str(fixture_source_path)]),
    )
    one_plan_record, one_receipt_record, one_operation_id = import_inline(managed_media_bundle, http_request_payload, lookup_key_name)
    assert one_receipt_record.status == "completed" and one_receipt_record.created_count == 1
    managed_asset_record = managed_media_bundle.runtime.asset_record_service.read_asset_detail(one_receipt_record.created[0].asset_id)
    with managed_media_bundle.database.open_read_session() as one_session_record:
        artifact_file_path = one_session_record.query(ManagedFileRecord).filter(ManagedFileRecord.media_asset_id == managed_asset_record.id).one()
        return managed_asset_record.id, managed_asset_record.row_version, artifact_file_path.managed_file_id, artifact_file_path.managed_file_stored_filename


def run_media_repair_benchmark(execution_context_record: ScenarioContext) -> None:
    """Run media repair benchmark.

    Args:
        execution_context_record: Value supplied as execution context record.
    """
    artifact_root_record = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_record.mkdir(parents=True, exist_ok=True)
    variants_record_value = ("asset-rename", "repair-missing-file")
    if execution_context_record.mode == "trace":
        variants_record_value = ("repair-missing-file",)
    for label_record_value in variants_record_value:
        for item_position_index in range(execution_context_record.warmup + execution_context_record.runs):
            is_warmup_record_value = item_position_index < execution_context_record.warmup
            with tempfile.TemporaryDirectory(prefix="repair-bench-", dir=artifact_root_record) as temporary_record_value:
                project_root_path = Path(temporary_record_value)
                fixture_source_path = project_root_path / "source.fits"
                write_fits_fixture(fixture_source_path, 1000 + item_position_index)
                managed_media_bundle = create_media(project_root_path / "run")
                try:
                    asset_id_record, version_record_value, managed_file_identifier, stored_filename_record = import_single_asset(
                        project_root_path,
                        fixture_source_path,
                        managed_media_bundle,
                        f"media-repair-setup-{item_position_index}",
                    )
                    benchmark_trial_record = execution_context_record.trial(
                        label_record_value,
                        item_position_index,
                        is_declared_trial_warmup=is_warmup_record_value,
                        declared_trial_load={"operation": label_record_value, "width": 128, "height": 128},
                        declared_trial_database=managed_media_bundle.database,
                    )
                    phases_record_value: dict[str, int | float] = {}
                    if label_record_value == "asset-rename":
                        new_name_record = f"Renamed {item_position_index} {fixture_source_path.stem}"
                        old_directory_record = managed_media_bundle.runtime.managed_media_paths.resolve_asset_directory(
                            "image", managed_media_bundle.runtime.asset_record_service.read_asset_detail(asset_id_record).name
                        )
                        new_directory_record = managed_media_bundle.runtime.managed_media_paths.resolve_asset_directory("image", new_name_record)

                        def run_repair_operation(*, operation_asset_id=asset_id_record, managed_media_bundle=managed_media_bundle, measurement_new_name=new_name_record, benchmark_trial_record=benchmark_trial_record, declared_operation_version=version_record_value):
                            """Run the media repair operation with the current case's inputs.

                            Args:
                                operation_asset_id: Value supplied as operation asset id.
                                managed_media_bundle: Value supplied as managed media bundle.
                                measurement_new_name: Value supplied as measurement new name.
                                benchmark_trial_record: Value supplied as benchmark trial record.
                                declared_operation_version: Value supplied as declared operation version.
                            """
                            with begin_benchmark_phase(benchmark_trial_record):
                                return managed_media_bundle.runtime.asset_record_service.update_asset_details(
                                    operation_asset_id,
                                    AssetPatch(expected_version=declared_operation_version, name=measurement_new_name),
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
                                operation_result_record: Value supplied as operation result record.
                                declared_asset_id: Value supplied as declared asset id.
                                item_position_index: Value supplied as item position index.
                                measurement_new_directory: Value supplied as measurement new directory.
                                measurement_new_name: Value supplied as measurement new name.
                                measurement_old_directory: Value supplied as measurement old directory.
                                measurement_stored_filename: Value supplied as measurement stored filename.
                            """
                            assert operation_result_record.name == measurement_new_name and operation_result_record.id == declared_asset_id
                            assert measurement_new_directory.is_dir() and not measurement_old_directory.exists()
                            managed_file_records = list(measurement_new_directory.iterdir())
                            assert [recorded_entry_measurement.name for recorded_entry_measurement in managed_file_records] == [measurement_stored_filename]
                            with fits.open(managed_file_records[0], memmap=False) as hdus_record_value:
                                assert np.all(hdus_record_value[0].data == 1000 + item_position_index)

                        benchmark_trial_record.measure(
                            run_repair_operation,
                            validate_record_value_callback=validate_repair_result,
                            declared_check_record="asset rename moves the registered directory without changing pixels",
                            collected_metric_records=phases_record_value,
                        )
                    else:
                        managed_path_record = managed_media_bundle.runtime.managed_media_paths.resolve_managed_file_path(
                            managed_media_bundle.runtime.managed_media_paths.build_asset_relative_key(
                                "image",
                                managed_media_bundle.runtime.asset_record_service.read_asset_detail(asset_id_record).name,
                                stored_filename_record,
                            )
                        )
                        managed_path_record.unlink()
                        replacement_record_value = project_root_path / "replacement.fits"
                        write_fits_fixture(replacement_record_value, 9000 + item_position_index)

                        def run_repair_operation(
                            *,
                            operation_asset_id=asset_id_record,
                            managed_file_identifier=managed_file_identifier,
                            item_position_index=item_position_index,
                            managed_media_bundle=managed_media_bundle,
                            declared_operation_replacement=replacement_record_value,
                            benchmark_trial_record=benchmark_trial_record,
                            declared_operation_version=version_record_value,
                        ):
                            """Run the media repair operation with the current case's inputs.

                            Args:
                                operation_asset_id: Value supplied as operation asset id.
                                managed_file_identifier: Value supplied as managed file identifier.
                                item_position_index: Value supplied as item position index.
                                managed_media_bundle: Value supplied as managed media bundle.
                                declared_operation_replacement: Value supplied as declared operation replacement.
                                benchmark_trial_record: Value supplied as benchmark trial record.
                                declared_operation_version: Value supplied as declared operation version.
                            """
                            with begin_benchmark_phase(benchmark_trial_record):
                                operation_preview_result = restore_managed_media_file(
                                    managed_media_bundle.runtime,
                                    operation_asset_id,
                                    managed_file_identifier,
                                    RepairInput(
                                        expected_version=declared_operation_version,
                                        source=HostPathsSource(kind="host_paths", paths=[str(declared_operation_replacement)]),
                                        idempotency_key=f"repair-{item_position_index}",
                                    ),
                                    operation_caller_scope="workbench",
                                )
                                assert operation_preview_result.confirmation
                                operation_accepted_record = restore_managed_media_file(
                                    managed_media_bundle.runtime,
                                    operation_asset_id,
                                    managed_file_identifier,
                                    RepairInput(
                                        expected_version=declared_operation_version,
                                        source=HostPathsSource(kind="host_paths", paths=[str(declared_operation_replacement)]),
                                        idempotency_key=f"repair-{item_position_index}",
                                        confirmation=operation_preview_result.confirmation,
                                    ),
                                    operation_caller_scope="workbench",
                                )
                                managed_media_bundle.runner.jobs[operation_accepted_record.operation_id](MediaOperationControlState(Event(), Event()))
                                return read_operation_detail(managed_media_bundle.runtime, operation_accepted_record.operation_id)

                        def validate_repair_result(
                            declared_detail_record, *, declared_asset_id=asset_id_record, item_position_index=item_position_index, declared_managed_path=managed_path_record, managed_media_bundle=managed_media_bundle, declared_version_record=version_record_value
                        ) -> None:
                            """Check the expected media repair outcome for this iteration.

                            Args:
                                declared_detail_record: Value supplied as declared detail record.
                                declared_asset_id: Value supplied as declared asset id.
                                item_position_index: Value supplied as item position index.
                                declared_managed_path: Value supplied as declared managed path.
                                managed_media_bundle: Value supplied as managed media bundle.
                                declared_version_record: Value supplied as declared version record.
                            """
                            assert declared_detail_record.status == "completed" and not declared_detail_record.cleanup_pending, declared_detail_record
                            assert declared_detail_record.result and declared_detail_record.result.get("repaired") is True, declared_detail_record
                            assert managed_media_bundle.runtime.asset_record_service.read_asset_detail(declared_asset_id).row_version == declared_version_record + 1
                            with fits.open(declared_managed_path, memmap=False) as hdus_record_value:
                                assert np.all(hdus_record_value[0].data == 9000 + item_position_index)

                        benchmark_trial_record.measure(
                            run_repair_operation,
                            validate_record_value_callback=validate_repair_result,
                            declared_check_record="missing file replacement binds the original asset and records repair",
                            collected_metric_records=phases_record_value,
                        )
                finally:
                    managed_media_bundle.close()


SCENARIOS = (
    Scenario(
        id="workflow.media_repair",
        layer="workflow",
        business="media_management",
        title="Asset rename and missing-file repair",
        description="Production directory rename and repair preview/confirmation/worker flow with file and database verification.",
        owner="tests/performance/workflow",
        entry="tests/performance/workflow/media_repair.py",
        runner=run_media_repair_benchmark,
        scales={"smoke": {}, "standard": {}},
        tags=("repair", "rename", "reassociate", "v16"),
    ),
)
