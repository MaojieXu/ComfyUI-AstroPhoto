"""Production service write flows, transactions and change notifications."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

from tests.performance.support.media import create_media
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models import (
    EquipmentProfileRecord,
    EquipmentSetupLinkRecord,
    EquipmentSetupRecord,
    ManagedFileRecord,
    MediaAssetRecord,
)
from astrophoto.schemas.assets import AssetPatch, FramePatch
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto.schemas.equipment_common import DeleteInput
from astrophoto.schemas.equipment_setup import SetupCreate, SetupPatch
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokenCodec


def begin_benchmark_phase(benchmark_trial_record):
    """Begin benchmark phase.

    Args:
        benchmark_trial_record: Value supplied as benchmark trial record.
    """
    return benchmark_trial_record.profiler.span("scenario.total", declared_span_category="scenario") if benchmark_trial_record.profiler is not None else nullcontext()


def create_asset_fixture(managed_media_bundle, seed_asset_notifications: list[DatabaseChangeScope]) -> tuple[int, int, int]:
    """Create asset fixture.

    Args:
        managed_media_bundle: Value supplied as managed media bundle.
        seed_asset_notifications: Value supplied as seed asset notifications.
    """
    with managed_media_bundle.database.open_write_transaction() as database_write_transaction:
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


def run_service_variant(execution_context_record: ScenarioContext, project_root_path: Path, declared_variant_label: str, item_position_index: int, is_declared_variant_warmup: bool) -> None:
    """Run service variant.

    Args:
        execution_context_record: Value supplied as execution context record.
        project_root_path: Value supplied as project root path.
        declared_variant_label: Value supplied as declared variant label.
        item_position_index: Value supplied as item position index.
        is_declared_variant_warmup: Whether declared variant warmup.
    """
    variant_notifications_record_values: list[DatabaseChangeScope] = []
    managed_media_bundle = create_media(project_root_path, on_change=variant_notifications_record_values.append)
    try:
        benchmark_trial_record = execution_context_record.trial(
            declared_variant_label,
            item_position_index,
            is_declared_trial_warmup=is_declared_variant_warmup,
            declared_trial_load={"operation": declared_variant_label},
            declared_trial_database=managed_media_bundle.database,
        )
        variant_tokens_record = EquipmentTokenCodec("bench", "bench")
        variant_equipment_record = EquipmentProfileService(managed_media_bundle.database, variant_tokens_record)
        variant_setups_record = EquipmentSetupService(managed_media_bundle.database, variant_tokens_record)
        variant_phases_record: dict[str, int | float] = {}

        if declared_variant_label == "equipment-crud":

            def run_service_operation():
                """Run service operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    phase_start_timestamp = time.perf_counter()
                    operation_created_record = variant_equipment_record.create_equipment_profile(
                        EquipmentCreate(name="Bench Camera", product_name="ASI", equipment_type="camera")
                    ).confirmed_write_result
                    variant_phases_record["create_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                    measurement_updated_at = time.perf_counter()
                    operation_updated_record = variant_equipment_record.update_equipment_profile(
                        operation_created_record.id, EquipmentPatch(expected_version=operation_created_record.row_version, notes="Bench")
                    ).confirmed_write_result
                    variant_phases_record["update_ms"] = (time.perf_counter() - measurement_updated_at) * 1000
                    operation_impact_record = variant_equipment_record.read_equipment_deletion_impact(operation_created_record.id)
                    assert operation_impact_record.allowed and operation_impact_record.confirmation
                    measurement_deleted_at = time.perf_counter()
                    variant_equipment_record.delete_equipment_profile(
                        operation_created_record.id,
                        DeleteInput(expected_version=operation_impact_record.row_version, confirmation=operation_impact_record.confirmation),
                    )
                    variant_phases_record["delete_ms"] = (time.perf_counter() - measurement_deleted_at) * 1000
                    return operation_updated_record, list(variant_notifications_record_values)

            def validate_service_result(declared_outcome_record) -> None:
                """Validate service result.

                Args:
                    declared_outcome_record: Value supplied as declared outcome record.
                """
                updated_record_value, changes_record_value = declared_outcome_record
                assert updated_record_value.notes == "Bench" and updated_record_value.row_version == 2
                assert changes_record_value.count(DatabaseChangeScope.EQUIPMENT) == 3
                assert not any(change_record_value is DatabaseChangeScope.LIBRARY for change_record_value in changes_record_value)

            benchmark_trial_record.measure(run_service_operation, validate_record_value_callback=validate_service_result, declared_check_record="equipment CRUD records three notifications", collected_metric_records=variant_phases_record)
            return

        if declared_variant_label == "setup-crud":

            def run_service_operation():
                """Run service operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    operation_camera_record = variant_equipment_record.create_equipment_profile(
                        EquipmentCreate(name="Setup Camera", product_name="ASI", equipment_type="camera")
                    ).confirmed_write_result
                    measurement_filter_device = variant_equipment_record.create_equipment_profile(
                        EquipmentCreate(name="Setup Filter", product_name="7nm", equipment_type="filter")
                    ).confirmed_write_result
                    phase_start_timestamp = time.perf_counter()
                    operation_created_record = variant_setups_record.create_setup_profile(
                        SetupCreate(name="Bench Setup", camera_id=operation_camera_record.id, filter_ids=[measurement_filter_device.id])
                    ).confirmed_write_result
                    variant_phases_record["create_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                    operation_changed_record = variant_setups_record.update_setup_profile(
                        operation_created_record.id, SetupPatch(expected_version=operation_created_record.row_version, notes="Bench")
                    ).confirmed_write_result
                    operation_impact_record = variant_setups_record.read_setup_deletion_impact(operation_created_record.id)
                    assert operation_impact_record.allowed
                    variant_setups_record.delete_setup_profile(
                        operation_created_record.id,
                        DeleteInput(expected_version=operation_impact_record.row_version, confirmation=operation_impact_record.confirmation),
                    )
                    # The devices are no longer referenced by the deleted setup.
                    for operation_device_record in (measurement_filter_device, operation_camera_record):
                        operation_current_record = variant_equipment_record.read_equipment_deletion_impact(operation_device_record.id)
                        variant_equipment_record.delete_equipment_profile(
                            operation_device_record.id,
                            DeleteInput(expected_version=operation_current_record.row_version, confirmation=operation_current_record.confirmation),
                        )
                    return operation_changed_record, list(variant_notifications_record_values)

            def validate_service_result(declared_outcome_record) -> None:
                """Validate service result.

                Args:
                    declared_outcome_record: Value supplied as declared outcome record.
                """
                changed_record_value, changes_record_value = declared_outcome_record
                assert changed_record_value.notes == "Bench" and changed_record_value.row_version == 2
                assert changes_record_value.count(DatabaseChangeScope.EQUIPMENT) >= 7

            benchmark_trial_record.measure(run_service_operation, validate_record_value_callback=validate_service_result, declared_check_record="setup CRUD and member notifications succeed", collected_metric_records=variant_phases_record)
            return

        if declared_variant_label == "asset-edit":
            variant_asset_id, variant_first_record, variant_second_record = create_asset_fixture(managed_media_bundle, variant_notifications_record_values)
            domain_service_instance = managed_media_bundle.runtime.asset_record_service

            def run_service_operation():
                """Run service operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    phase_start_timestamp = time.perf_counter()
                    operation_first_record = domain_service_instance.update_asset_details(
                        variant_asset_id, AssetPatch(expected_version=1, notes="Edited", frame_type="flat")
                    ).confirmed_write_result
                    variant_phases_record["first_update_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                    measurement_second_started = time.perf_counter()
                    operation_second_record = domain_service_instance.update_asset_details(
                        variant_asset_id,
                        AssetPatch(expected_version=operation_first_record.row_version, is_calibrated=True, role="intermediate"),
                    ).confirmed_write_result
                    variant_phases_record["second_update_ms"] = (time.perf_counter() - measurement_second_started) * 1000
                    return operation_second_record, list(variant_notifications_record_values)

            def validate_service_result(declared_outcome_record) -> None:
                """Validate service result.

                Args:
                    declared_outcome_record: Value supplied as declared outcome record.
                """
                recorded_measurement_value, changes_record_value = declared_outcome_record
                assert recorded_measurement_value.notes == "Edited" and recorded_measurement_value.frame_type == "flat"
                assert recorded_measurement_value.is_calibrated is True and recorded_measurement_value.role == "intermediate"
                assert changes_record_value.count(DatabaseChangeScope.LIBRARY) == 2

            benchmark_trial_record.measure(run_service_operation, validate_record_value_callback=validate_service_result, declared_check_record="asset edits preserve version and notifications", collected_metric_records=variant_phases_record)
            return

        if declared_variant_label == "asset-frame-exclusion":
            variant_asset_id, variant_first_recorded_record, variant_second_recorded_record = create_asset_fixture(managed_media_bundle, variant_notifications_record_values)
            domain_service_instance = managed_media_bundle.runtime.asset_record_service

            def run_service_operation():
                """Run service operation.
                """
                with begin_benchmark_phase(benchmark_trial_record):
                    phase_start_timestamp = time.perf_counter()
                    operation_changed_record = domain_service_instance.set_frame_excluded(
                        variant_asset_id, variant_first_recorded_record, FramePatch(expected_version=1, excluded=True)
                    ).confirmed_write_result
                    variant_phases_record["exclude_ms"] = (time.perf_counter() - phase_start_timestamp) * 1000
                    operation_restored_record = domain_service_instance.set_frame_excluded(
                        variant_asset_id, variant_second_recorded_record, FramePatch(expected_version=operation_changed_record.row_version, excluded=True)
                    ).confirmed_write_result
                    return operation_changed_record, operation_restored_record, list(variant_notifications_record_values)

            def validate_service_result(declared_outcome_record) -> None:
                """Validate service result.

                Args:
                    declared_outcome_record: Value supplied as declared outcome record.
                """
                changed_record_value, restored_record_value, changes_record_value = declared_outcome_record
                assert changed_record_value.excluded_count == 1 and restored_record_value.excluded_count == 2
                assert changes_record_value.count(DatabaseChangeScope.LIBRARY) == 2

            benchmark_trial_record.measure(run_service_operation, validate_record_value_callback=validate_service_result, declared_check_record="frame exclusion updates counts and versions", collected_metric_records=variant_phases_record)
            return

        raise AssertionError(declared_variant_label)
    finally:
        managed_media_bundle.close()


def run_service_actions_benchmark(execution_context_record: ScenarioContext) -> None:
    """Run service actions benchmark.

    Args:
        execution_context_record: Value supplied as execution context record.
    """
    artifact_root_record = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root_record.mkdir(parents=True, exist_ok=True)
    variants_record_value = (
        "equipment-crud",
        "setup-crud",
        "asset-edit",
        "asset-frame-exclusion",
    )
    if execution_context_record.mode == "trace":
        variants_record_value = ("asset-edit",)
    for label_record_value in variants_record_value:
        for item_position_index in range(execution_context_record.warmup + execution_context_record.runs):
            is_warmup_record_value = item_position_index < execution_context_record.warmup
            with tempfile.TemporaryDirectory(prefix="service-bench-", dir=artifact_root_record) as temporary_record_value:
                run_service_variant(execution_context_record, Path(temporary_record_value), label_record_value, item_position_index, is_warmup_record_value)


SCENARIOS = (
    Scenario(
        id="workflow.service_actions",
        layer="workflow",
        business="service_writes",
        title="Service write actions, transaction counts and notifications",
        description="Equipment/setup CRUD, and asset edit/exclusion through production services.",
        owner="tests/performance/workflow",
        entry="tests/performance/workflow/service_actions.py",
        runner=run_service_actions_benchmark,
        scales={"smoke": {}, "standard": {}},
        tags=("service", "crud", "notifications", "transaction", "v18"),
    ),
)
