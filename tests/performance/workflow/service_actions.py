"""Production service write flows, transactions and change notifications."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

from tests.performance.support.media import create_isolated_media_environment
from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)

from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models import (
    EquipmentProfileRecord,
    EquipmentSetupLinkRecord,
    EquipmentSetupRecord,
    ManagedFileRecord,
    MediaAssetRecord,
)
from astrophoto.schemas.assets import AssetFramePatchInput, AssetMetadataPatchInput
from astrophoto.schemas.equipment import (
    EquipmentProfileCreateInput,
    EquipmentProfilePatchInput,
)
from astrophoto.schemas.equipment_common import EquipmentDeletionInput
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupPatchInput,
)
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokenCodec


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


def create_asset_fixture(managed_media_bundle, seed_asset_notifications: list[DatabaseChangeScope]) -> tuple[int, int, int]:
    """Seed equipment and one two-frame sequence for asset service write benchmarks.

    Args:
        managed_media_bundle: Isolated media environment whose database receives fixture rows.
        seed_asset_notifications: Change-scope list cleared after fixture seeding completes.
    """
    with managed_media_bundle.benchmark_database_manager.open_write_transaction() as database_write_transaction:
        seed_asset_camera = EquipmentProfileRecord(
            equipment_profile_name="Camera",
            equipment_name_key="camera",
            equipment_profile_equipment_type="camera",
            equipment_profile_product_name="ASI",
        )
        seed_asset_filter_device = EquipmentProfileRecord(
            equipment_profile_name="Ha",
            equipment_name_key="ha",
            equipment_profile_equipment_type="filter",
            equipment_profile_product_name="7nm",
        )
        seed_asset_setup = EquipmentSetupRecord(equipment_profile_name="Night rig", equipment_name_key="night rig", equipment_profile_status="active")
        database_write_transaction.database_write_session.add_all([seed_asset_camera, seed_asset_filter_device, seed_asset_setup])
        database_write_transaction.database_write_session.flush()
        database_write_transaction.database_write_session.add_all(
            [
                EquipmentSetupLinkRecord(
                    equipment_setup_id=seed_asset_setup.equipment_profile_id,
                    equipment_profile_id=seed_asset_camera.equipment_profile_id,
                    equipment_setup_link_role="camera",
                    equipment_setup_link_position=0,
                ),
                EquipmentSetupLinkRecord(
                    equipment_setup_id=seed_asset_setup.equipment_profile_id,
                    equipment_profile_id=seed_asset_filter_device.equipment_profile_id,
                    equipment_setup_link_role="filter",
                    equipment_setup_link_position=0,
                ),
            ]
        )
        managed_asset_record = MediaAssetRecord(
            asset_media_type="sequence",
            media_asset_origin="imported",
            media_asset_name="Journey sequence",
            asset_name_key="journey sequence",
            media_asset_role="capture",
            asset_frame_type="light",
            is_asset_calibrated=False,
            asset_exposure_seconds=300.0,
            media_asset_camera_id=seed_asset_camera.equipment_profile_id,
            media_asset_filter_id=seed_asset_filter_device.equipment_profile_id,
            equipment_setup_id=seed_asset_setup.equipment_profile_id,
            asset_row_version=1,
        )
        database_write_transaction.database_write_session.add(managed_asset_record)
        database_write_transaction.database_write_session.flush()
        measurement_row_records = []
        for seed_asset_position in range(2):
            measurement_row_record = ManagedFileRecord(
                media_asset_id=managed_asset_record.media_asset_id,
                managed_file_position=seed_asset_position,
                managed_file_original_filename=f"frame_{seed_asset_position}.fits",
                managed_file_stored_filename=f"frame_{seed_asset_position}.fits",
                stored_name_key=f"frame_{seed_asset_position}.fits",
                managed_file_format="fits",
                managed_file_size_bytes=128,
                image_width_pixels=16,
                image_height_pixels=16,
                image_channel_count=1,
                managed_file_pixel_representation="mono",
                managed_file_bit_depth=16,
                managed_file_sample_type="uint16",
                managed_file_registered_fingerprint={
                    "size_bytes": 128,
                    "modified_ns": seed_asset_position + 1,
                    "device": 1,
                    "inode": seed_asset_position + 1,
                },
                managed_file_media_properties={"array_shape": [16, 16]},
                managed_file_conversion={"source_format": "fits", "conversion_method": "copy"},
            )
            database_write_transaction.database_write_session.add(measurement_row_record)
            measurement_row_records.append(measurement_row_record)
        database_write_transaction.database_write_session.flush()
        resource_identifier_values = managed_asset_record.media_asset_id, measurement_row_records[0].managed_file_id, measurement_row_records[1].managed_file_id
    seed_asset_notifications.clear()
    return resource_identifier_values


def run_service_variant(
    execution_context_record: BenchmarkScenarioContext,
    project_root_path: Path,
    declared_variant_label: str,
    item_position_index: int,
    is_declared_variant_warmup: bool,
) -> None:
    """Measure one production service write workflow inside an isolated library.

    Args:
        execution_context_record: Scenario context supplying mode, trial counts and row collection.
        project_root_path: Temporary directory hosting the isolated benchmark media environment.
        declared_variant_label: Service workflow variant selected for this trial.
        item_position_index: Zero-based trial index used for deterministic measured operations.
        is_declared_variant_warmup: Whether this trial is discarded as warmup.
    """
    published_database_scopes: list[DatabaseChangeScope] = []
    managed_media_bundle = create_isolated_media_environment(
        project_root_path,
        database_change_callback=published_database_scopes.append,
    )
    try:
        benchmark_trial_record = execution_context_record.create_trial_context(
            declared_variant_label,
            item_position_index,
            is_declared_trial_warmup=is_declared_variant_warmup,
            declared_trial_load={"operation": declared_variant_label},
            declared_trial_database=managed_media_bundle.benchmark_database_manager,
        )
        variant_tokens_record = EquipmentTokenCodec("bench", "bench")
        variant_equipment_record = EquipmentProfileService(
            managed_media_bundle.benchmark_database_manager, variant_tokens_record
        )
        variant_setups_record = EquipmentSetupService(
            managed_media_bundle.benchmark_database_manager, variant_tokens_record
        )
        variant_phases_record: dict[str, int | float] = {}

        if declared_variant_label == "equipment-crud":

            def run_service_operation():
                """Run service operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    phase_start_timestamp = time.perf_counter()
                    operation_created_record = variant_equipment_record.create_equipment_profile(
                        EquipmentProfileCreateInput(
                            name="Bench Camera",
                            product_name="ASI",
                            equipment_type="camera",
                        )
                    ).confirmed_write_result
                    variant_phases_record["create_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                    measurement_updated_at = time.perf_counter()
                    operation_updated_record = variant_equipment_record.update_equipment_profile(
                        operation_created_record.equipment_profile_identifier,
                        EquipmentProfilePatchInput(
                            expected_version=operation_created_record.profile_row_version,
                            notes="Bench",
                        ),
                    ).confirmed_write_result
                    variant_phases_record["update_ms"] = (time.perf_counter() - measurement_updated_at) * 1000
                    operation_impact_record = variant_equipment_record.read_equipment_deletion_impact(
                        operation_created_record.equipment_profile_identifier
                    )
                    assert operation_impact_record.is_deletion_allowed and operation_impact_record.deletion_confirmation_token
                    measurement_deleted_at = time.perf_counter()
                    variant_equipment_record.delete_equipment_profile(
                        operation_created_record.equipment_profile_identifier,
                        EquipmentDeletionInput(
                            expected_version=operation_impact_record.resource_row_version,
                            confirmation=operation_impact_record.deletion_confirmation_token,
                        ),
                    )
                    variant_phases_record["delete_ms"] = (time.perf_counter() - measurement_deleted_at) * 1000
                    return operation_updated_record, list(published_database_scopes)

            def validate_service_result(declared_outcome_record) -> None:
                """Validate service result.

                Args:
                    declared_outcome_record: Updated equipment profile and published change scopes.
                """
                updated_equipment_profile, published_change_scopes = declared_outcome_record
                assert updated_equipment_profile.profile_notes_text == "Bench" and updated_equipment_profile.profile_row_version == 2
                assert published_change_scopes.count(DatabaseChangeScope.EQUIPMENT) == 3
                assert not any(published_change_scope is DatabaseChangeScope.LIBRARY for published_change_scope in published_change_scopes)

            benchmark_trial_record.measure_operation_call(run_service_operation, validate_record_value_callback=validate_service_result, declared_check_record="equipment CRUD records three notifications", collected_metric_records=variant_phases_record)
            return

        if declared_variant_label == "setup-crud":

            def run_service_operation():
                """Run service operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    operation_camera_record = variant_equipment_record.create_equipment_profile(
                        EquipmentProfileCreateInput(
                            name="Setup Camera",
                            product_name="ASI",
                            equipment_type="camera",
                        )
                    ).confirmed_write_result
                    measurement_filter_device = variant_equipment_record.create_equipment_profile(
                        EquipmentProfileCreateInput(
                            name="Setup Filter",
                            product_name="7nm",
                            equipment_type="filter",
                        )
                    ).confirmed_write_result
                    phase_start_timestamp = time.perf_counter()
                    operation_created_record = variant_setups_record.create_setup_profile(
                        EquipmentSetupCreateInput(
                            name="Bench Setup",
                            camera_id=operation_camera_record.equipment_profile_identifier,
                            filter_ids=[
                                measurement_filter_device.equipment_profile_identifier
                            ],
                        )
                    ).confirmed_write_result
                    variant_phases_record["create_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                    operation_changed_record = variant_setups_record.update_setup_profile(
                        operation_created_record.equipment_profile_identifier,
                        EquipmentSetupPatchInput(
                            expected_version=operation_created_record.profile_row_version,
                            notes="Bench",
                        ),
                    ).confirmed_write_result
                    operation_impact_record = variant_setups_record.read_setup_deletion_impact(
                        operation_created_record.equipment_profile_identifier
                    )
                    assert operation_impact_record.is_deletion_allowed
                    variant_setups_record.delete_setup_profile(
                        operation_created_record.equipment_profile_identifier,
                        EquipmentDeletionInput(
                            expected_version=operation_impact_record.resource_row_version,
                            confirmation=operation_impact_record.deletion_confirmation_token,
                        ),
                    )
                    # The devices are no longer referenced by the deleted setup.
                    for operation_device_record in (measurement_filter_device, operation_camera_record):
                        operation_current_record = variant_equipment_record.read_equipment_deletion_impact(
                            operation_device_record.equipment_profile_identifier
                        )
                        variant_equipment_record.delete_equipment_profile(
                            operation_device_record.equipment_profile_identifier,
                            EquipmentDeletionInput(
                                expected_version=operation_current_record.resource_row_version,
                                confirmation=operation_current_record.deletion_confirmation_token,
                            ),
                        )
                    return operation_changed_record, list(published_database_scopes)

            def validate_service_result(declared_outcome_record) -> None:
                """Validate service result.

                Args:
                    declared_outcome_record: Updated setup profile and published change scopes.
                """
                updated_setup_profile, published_change_scopes = declared_outcome_record
                assert updated_setup_profile.profile_notes_text == "Bench" and updated_setup_profile.profile_row_version == 2
                assert published_change_scopes.count(DatabaseChangeScope.EQUIPMENT) >= 7

            benchmark_trial_record.measure_operation_call(run_service_operation, validate_record_value_callback=validate_service_result, declared_check_record="setup CRUD and member notifications succeed", collected_metric_records=variant_phases_record)
            return

        if declared_variant_label == "asset-edit":
            variant_asset_id, variant_first_record, variant_second_record = create_asset_fixture(managed_media_bundle, published_database_scopes)
            domain_service_instance = managed_media_bundle.media_runtime_service.asset_record_service

            def run_service_operation():
                """Run service operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    phase_start_timestamp = time.perf_counter()
                    operation_first_record = domain_service_instance.update_asset_details(
                        variant_asset_id,
                        AssetMetadataPatchInput(
                            expected_version=1, notes="Edited", frame_type="flat"
                        ),
                    ).confirmed_write_result
                    variant_phases_record["first_update_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                    measurement_second_started = time.perf_counter()
                    operation_second_record = domain_service_instance.update_asset_details(
                        variant_asset_id,
                        AssetMetadataPatchInput(
                            expected_version=operation_first_record.asset_row_version,
                            is_calibrated=True,
                            role="intermediate",
                        ),
                    ).confirmed_write_result
                    variant_phases_record["second_update_ms"] = (time.perf_counter() - measurement_second_started) * 1000
                    return operation_second_record, list(published_database_scopes)

            def validate_service_result(declared_outcome_record) -> None:
                """Validate service result.

                Args:
                    declared_outcome_record: Updated asset detail and published change scopes.
                """
                updated_asset_detail, published_change_scopes = declared_outcome_record
                assert updated_asset_detail.asset_notes_text == "Edited" and updated_asset_detail.asset_frame_type == "flat"
                assert updated_asset_detail.is_asset_calibrated is True and updated_asset_detail.asset_role_kind == "intermediate"
                assert published_change_scopes.count(DatabaseChangeScope.LIBRARY) == 2

            benchmark_trial_record.measure_operation_call(run_service_operation, validate_record_value_callback=validate_service_result, declared_check_record="asset edits preserve version and notifications", collected_metric_records=variant_phases_record)
            return

        if declared_variant_label == "asset-frame-exclusion":
            variant_asset_id, variant_first_recorded_record, variant_second_recorded_record = create_asset_fixture(managed_media_bundle, published_database_scopes)
            domain_service_instance = managed_media_bundle.media_runtime_service.asset_record_service

            def run_service_operation():
                """Run service operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    phase_start_timestamp = time.perf_counter()
                    operation_changed_record = domain_service_instance.set_frame_excluded(
                        variant_asset_id,
                        variant_first_recorded_record,
                        AssetFramePatchInput(expected_version=1, excluded=True),
                    ).confirmed_write_result
                    variant_phases_record["exclude_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                    operation_restored_record = domain_service_instance.set_frame_excluded(
                        variant_asset_id,
                        variant_second_recorded_record,
                        AssetFramePatchInput(
                            expected_version=operation_changed_record.asset_row_version,
                            excluded=True,
                        ),
                    ).confirmed_write_result
                    return operation_changed_record, operation_restored_record, list(published_database_scopes)

            def validate_service_result(declared_outcome_record) -> None:
                """Validate service result.

                Args:
                    declared_outcome_record: Two frame-change records and their published change scopes.
                """
                changed_frame_result, restored_frame_result, published_change_scopes = declared_outcome_record
                assert changed_frame_result.excluded_file_count == 1 and restored_frame_result.excluded_file_count == 2
                assert published_change_scopes.count(DatabaseChangeScope.LIBRARY) == 2

            benchmark_trial_record.measure_operation_call(run_service_operation, validate_record_value_callback=validate_service_result, declared_check_record="frame exclusion updates counts and versions", collected_metric_records=variant_phases_record)
            return

        raise AssertionError(declared_variant_label)
    finally:
        managed_media_bundle.close_isolated_environment()


def run_service_actions_benchmark(
    execution_context_record: BenchmarkScenarioContext,
) -> None:
    """Measure production service write actions, transaction counts and change notifications.

    Args:
        execution_context_record: Scenario context supplying workload scale, trials and result collection.
    """
    artifact_root_record = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_record.mkdir(parents=True, exist_ok=True)
    selected_variant_labels = (
        "equipment-crud",
        "setup-crud",
        "asset-edit",
        "asset-frame-exclusion",
    )
    if execution_context_record.execution_mode_name == "trace":
        selected_variant_labels = ("asset-edit",)
    for variant_label_text in selected_variant_labels:
        for item_position_index in range(
            execution_context_record.warmup_trial_count
            + execution_context_record.formal_trial_count
        ):
            is_warmup_round = (
                item_position_index < execution_context_record.warmup_trial_count
            )
            with tempfile.TemporaryDirectory(prefix="service-bench-", dir=artifact_root_record) as temporary_directory_path:
                run_service_variant(execution_context_record, Path(temporary_directory_path), variant_label_text, item_position_index, is_warmup_round)


WORKFLOW_SERVICE_ACTIONS_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="workflow.service_actions",
        scenario_layer_name="workflow",
        business_domain_name="service_writes",
        scenario_display_title="Service write actions, transaction counts and notifications",
        scenario_description_text="Equipment/setup CRUD, and asset edit/exclusion through production services.",
        scenario_owner_name="tests/performance/workflow",
        scenario_entry_file_path="tests/performance/workflow/service_actions.py",
        scenario_runner_callback=run_service_actions_benchmark,
        scale_definitions_by_name={"smoke": {}, "standard": {}},
        search_tag_names=("service", "crud", "notifications", "transaction", "v18"),
    ),
)
