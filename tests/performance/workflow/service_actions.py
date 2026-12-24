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


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _seed_asset(media, notifications: list[DatabaseChangeScope]) -> tuple[int, int, int]:
    with media.database.open_write_transaction() as tx:
        camera = EquipmentProfileRecord(
            equipment_profile_name="Camera",
            equipment_name_key="camera",
            equipment_profile_equipment_type="camera",
            equipment_profile_product_name="ASI",
        )
        filter_device = EquipmentProfileRecord(
            equipment_profile_name="Ha",
            equipment_name_key="ha",
            equipment_profile_equipment_type="filter",
            equipment_profile_product_name="7nm",
        )
        setup = EquipmentSetupRecord(equipment_profile_name="Night rig", equipment_name_key="night rig", equipment_profile_status="active")
        tx.database_write_session.add_all([camera, filter_device, setup])
        tx.database_write_session.flush()
        tx.database_write_session.add_all(
            [
                EquipmentSetupLinkRecord(
                    equipment_setup_id=setup.equipment_profile_id,
                    equipment_profile_id=camera.equipment_profile_id,
                    equipment_setup_link_role="camera",
                    equipment_setup_link_position=0,
                ),
                EquipmentSetupLinkRecord(
                    equipment_setup_id=setup.equipment_profile_id,
                    equipment_profile_id=filter_device.equipment_profile_id,
                    equipment_setup_link_role="filter",
                    equipment_setup_link_position=0,
                ),
            ]
        )
        asset = MediaAssetRecord(
            asset_media_type="sequence",
            media_asset_origin="imported",
            media_asset_name="Journey sequence",
            asset_name_key="journey sequence",
            media_asset_role="capture",
            asset_frame_type="light",
            is_asset_calibrated=False,
            asset_exposure_seconds=300.0,
            media_asset_camera_id=camera.equipment_profile_id,
            media_asset_filter_id=filter_device.equipment_profile_id,
            equipment_setup_id=setup.equipment_profile_id,
            asset_row_version=1,
        )
        tx.database_write_session.add(asset)
        tx.database_write_session.flush()
        rows = []
        for position in range(2):
            row = ManagedFileRecord(
                media_asset_id=asset.media_asset_id,
                managed_file_position=position,
                managed_file_original_filename=f"frame_{position}.fits",
                managed_file_stored_filename=f"frame_{position}.fits",
                stored_name_key=f"frame_{position}.fits",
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
                    "modified_ns": position + 1,
                    "device": 1,
                    "inode": position + 1,
                },
                managed_file_media_properties={"array_shape": [16, 16]},
                managed_file_conversion={"source_format": "fits", "conversion_method": "copy"},
            )
            tx.database_write_session.add(row)
            rows.append(row)
        tx.database_write_session.flush()
        ids = asset.media_asset_id, rows[0].managed_file_id, rows[1].managed_file_id
    notifications.clear()
    return ids


def _run_variant(context: ScenarioContext, root: Path, label: str, index: int, warmup: bool) -> None:
    notifications: list[DatabaseChangeScope] = []
    media = create_media(root, on_change=notifications.append)
    try:
        trial = context.trial(
            label,
            index,
            warmup=warmup,
            load={"operation": label},
            database=media.database,
        )
        tokens = EquipmentTokenCodec("bench", "bench")
        equipment = EquipmentProfileService(media.database, tokens)
        setups = EquipmentSetupService(media.database, tokens)
        phases: dict[str, int | float] = {}

        if label == "equipment-crud":

            def operation():
                with _scope(trial):
                    started = time.perf_counter()
                    created = equipment.create_equipment_profile(
                        EquipmentCreate(name="Bench Camera", product_name="ASI", equipment_type="camera")
                    ).confirmed_write_result
                    phases["create_ms"] = (time.perf_counter() - started) * 1000
                    updated_at = time.perf_counter()
                    updated = equipment.update_equipment_profile(
                        created.id, EquipmentPatch(expected_version=created.row_version, notes="Bench")
                    ).confirmed_write_result
                    phases["update_ms"] = (time.perf_counter() - updated_at) * 1000
                    impact = equipment.read_equipment_deletion_impact(created.id)
                    assert impact.allowed and impact.confirmation
                    deleted_at = time.perf_counter()
                    equipment.delete_equipment_profile(
                        created.id,
                        DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation),
                    )
                    phases["delete_ms"] = (time.perf_counter() - deleted_at) * 1000
                    return updated, list(notifications)

            def validate(outcome) -> None:
                updated, changes = outcome
                assert updated.notes == "Bench" and updated.row_version == 2
                assert changes.count(DatabaseChangeScope.EQUIPMENT) == 3
                assert not any(change is DatabaseChangeScope.LIBRARY for change in changes)

            trial.measure(operation, validate=validate, check="equipment CRUD records three notifications", metrics=phases)
            return

        if label == "setup-crud":

            def operation():
                with _scope(trial):
                    camera = equipment.create_equipment_profile(
                        EquipmentCreate(name="Setup Camera", product_name="ASI", equipment_type="camera")
                    ).confirmed_write_result
                    filter_device = equipment.create_equipment_profile(
                        EquipmentCreate(name="Setup Filter", product_name="7nm", equipment_type="filter")
                    ).confirmed_write_result
                    started = time.perf_counter()
                    created = setups.create_setup_profile(
                        SetupCreate(name="Bench Setup", camera_id=camera.id, filter_ids=[filter_device.id])
                    ).confirmed_write_result
                    phases["create_ms"] = (time.perf_counter() - started) * 1000
                    changed = setups.update_setup_profile(
                        created.id, SetupPatch(expected_version=created.row_version, notes="Bench")
                    ).confirmed_write_result
                    impact = setups.read_setup_deletion_impact(created.id)
                    assert impact.allowed
                    setups.delete_setup_profile(
                        created.id,
                        DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation),
                    )
                    # The devices are no longer referenced by the deleted setup.
                    for device in (filter_device, camera):
                        current = equipment.read_equipment_deletion_impact(device.id)
                        equipment.delete_equipment_profile(
                            device.id,
                            DeleteInput(expected_version=current.row_version, confirmation=current.confirmation),
                        )
                    return changed, list(notifications)

            def validate(outcome) -> None:
                changed, changes = outcome
                assert changed.notes == "Bench" and changed.row_version == 2
                assert changes.count(DatabaseChangeScope.EQUIPMENT) >= 7

            trial.measure(operation, validate=validate, check="setup CRUD and member notifications succeed", metrics=phases)
            return

        if label == "asset-edit":
            asset_id, _first, _second = _seed_asset(media, notifications)
            service = media.runtime.asset_record_service

            def operation():
                with _scope(trial):
                    started = time.perf_counter()
                    first = service.update_asset_details(
                        asset_id, AssetPatch(expected_version=1, notes="Edited", frame_type="flat")
                    ).confirmed_write_result
                    phases["first_update_ms"] = (time.perf_counter() - started) * 1000
                    second_started = time.perf_counter()
                    second = service.update_asset_details(
                        asset_id,
                        AssetPatch(expected_version=first.row_version, is_calibrated=True, role="intermediate"),
                    ).confirmed_write_result
                    phases["second_update_ms"] = (time.perf_counter() - second_started) * 1000
                    return second, list(notifications)

            def validate(outcome) -> None:
                value, changes = outcome
                assert value.notes == "Edited" and value.frame_type == "flat"
                assert value.is_calibrated is True and value.role == "intermediate"
                assert changes.count(DatabaseChangeScope.LIBRARY) == 2

            trial.measure(operation, validate=validate, check="asset edits preserve version and notifications", metrics=phases)
            return

        if label == "asset-frame-exclusion":
            asset_id, first, second = _seed_asset(media, notifications)
            service = media.runtime.asset_record_service

            def operation():
                with _scope(trial):
                    started = time.perf_counter()
                    changed = service.set_frame_excluded(
                        asset_id, first, FramePatch(expected_version=1, excluded=True)
                    ).confirmed_write_result
                    phases["exclude_ms"] = (time.perf_counter() - started) * 1000
                    restored = service.set_frame_excluded(
                        asset_id, second, FramePatch(expected_version=changed.row_version, excluded=True)
                    ).confirmed_write_result
                    return changed, restored, list(notifications)

            def validate(outcome) -> None:
                changed, restored, changes = outcome
                assert changed.excluded_count == 1 and restored.excluded_count == 2
                assert changes.count(DatabaseChangeScope.LIBRARY) == 2

            trial.measure(operation, validate=validate, check="frame exclusion updates counts and versions", metrics=phases)
            return

        raise AssertionError(label)
    finally:
        media.close()


def run(context: ScenarioContext) -> None:
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    variants = (
        "equipment-crud",
        "setup-crud",
        "asset-edit",
        "asset-frame-exclusion",
    )
    if context.mode == "trace":
        variants = ("asset-edit",)
    for label in variants:
        for index in range(context.warmup + context.runs):
            warmup = index < context.warmup
            with tempfile.TemporaryDirectory(prefix="service-bench-", dir=artifact_root) as temporary:
                _run_variant(context, Path(temporary), label, index, warmup)


SCENARIOS = (
    Scenario(
        id="workflow.service_actions",
        layer="workflow",
        business="service_writes",
        title="Service write actions, transaction counts and notifications",
        description="Equipment/setup CRUD, and asset edit/exclusion through production services.",
        owner="tests/performance/workflow",
        entry="tests/performance/workflow/service_actions.py",
        runner=run,
        scales={"smoke": {}, "standard": {}},
        tags=("service", "crud", "notifications", "transaction", "v18"),
    ),
)
