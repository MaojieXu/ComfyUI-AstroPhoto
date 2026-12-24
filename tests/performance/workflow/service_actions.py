"""Production service write flows, transactions and change notifications."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

from tests.performance.support.media import create_media
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.database import ChangeScope
from astrophoto.database.models import Asset, Equipment, EquipmentSetup, EquipmentSetupMember, ManagedFile
from astrophoto.schemas.assets import AssetPatch, FramePatch
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto.schemas.equipment_common import DeleteInput
from astrophoto.schemas.equipment_setup import SetupCreate, SetupPatch
from astrophoto.services.equipment.devices import EquipmentService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokens


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _seed_asset(media, notifications: list[ChangeScope]) -> tuple[int, int, int]:
    with media.database.write() as tx:
        camera = Equipment(name="Camera", name_key="camera", equipment_type="camera", product_name="ASI")
        filter_device = Equipment(name="Ha", name_key="ha", equipment_type="filter", product_name="7nm")
        setup = EquipmentSetup(name="Night rig", name_key="night rig", status="active")
        tx.session.add_all([camera, filter_device, setup])
        tx.session.flush()
        tx.session.add_all(
            [
                EquipmentSetupMember(setup_id=setup.id, equipment_id=camera.id, role="camera", position=0),
                EquipmentSetupMember(setup_id=setup.id, equipment_id=filter_device.id, role="filter", position=0),
            ]
        )
        asset = Asset(
            media_type="sequence",
            origin="imported",
            name="Journey sequence",
            name_key="journey sequence",
            role="capture",
            frame_type="light",
            is_calibrated=False,
            exposure_s=300.0,
            camera_id=camera.id,
            filter_id=filter_device.id,
            equipment_setup_id=setup.id,
            row_version=1,
        )
        tx.session.add(asset)
        tx.session.flush()
        rows = []
        for position in range(2):
            row = ManagedFile(
                asset_id=asset.id,
                position=position,
                original_filename=f"frame_{position}.fits",
                stored_filename=f"frame_{position}.fits",
                stored_name_key=f"frame_{position}.fits",
                file_format="fits",
                size_bytes=128,
                width=16,
                height=16,
                channels=1,
                pixel_representation="mono",
                bit_depth=16,
                sample_type="uint16",
                registered_fingerprint={
                    "size_bytes": 128,
                    "modified_ns": position + 1,
                    "device": 1,
                    "inode": position + 1,
                },
                media_properties={"array_shape": [16, 16]},
                conversion={"source_format": "fits", "conversion_method": "copy"},
            )
            tx.session.add(row)
            rows.append(row)
        tx.session.flush()
        ids = asset.id, rows[0].id, rows[1].id
    notifications.clear()
    return ids


def _run_variant(context: ScenarioContext, root: Path, label: str, index: int, warmup: bool) -> None:
    notifications: list[ChangeScope] = []
    media = create_media(root, on_change=notifications.append)
    try:
        trial = context.trial(
            label,
            index,
            warmup=warmup,
            load={"operation": label},
            database=media.database,
        )
        tokens = EquipmentTokens("bench", "bench")
        equipment = EquipmentService(media.database, tokens)
        setups = EquipmentSetupService(media.database, tokens)
        phases: dict[str, int | float] = {}

        if label == "equipment-crud":

            def operation():
                with _scope(trial):
                    started = time.perf_counter()
                    created = equipment.create(
                        EquipmentCreate(name="Bench Camera", product_name="ASI", equipment_type="camera")
                    ).confirmed_write_result
                    phases["create_ms"] = (time.perf_counter() - started) * 1000
                    updated_at = time.perf_counter()
                    updated = equipment.update(
                        created.id, EquipmentPatch(expected_version=created.row_version, notes="Bench")
                    ).confirmed_write_result
                    phases["update_ms"] = (time.perf_counter() - updated_at) * 1000
                    impact = equipment.deletion_impact(created.id)
                    assert impact.allowed and impact.confirmation
                    deleted_at = time.perf_counter()
                    equipment.delete(
                        created.id,
                        DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation),
                    )
                    phases["delete_ms"] = (time.perf_counter() - deleted_at) * 1000
                    return updated, list(notifications)

            def validate(outcome) -> None:
                updated, changes = outcome
                assert updated.notes == "Bench" and updated.row_version == 2
                assert changes.count(ChangeScope.EQUIPMENT) == 3
                assert not any(change is ChangeScope.LIBRARY for change in changes)

            trial.measure(operation, validate=validate, check="equipment CRUD records three notifications", metrics=phases)
            return

        if label == "setup-crud":

            def operation():
                with _scope(trial):
                    camera = equipment.create(
                        EquipmentCreate(name="Setup Camera", product_name="ASI", equipment_type="camera")
                    ).confirmed_write_result
                    filter_device = equipment.create(
                        EquipmentCreate(name="Setup Filter", product_name="7nm", equipment_type="filter")
                    ).confirmed_write_result
                    started = time.perf_counter()
                    created = setups.create(
                        SetupCreate(name="Bench Setup", camera_id=camera.id, filter_ids=[filter_device.id])
                    ).confirmed_write_result
                    phases["create_ms"] = (time.perf_counter() - started) * 1000
                    changed = setups.update(
                        created.id, SetupPatch(expected_version=created.row_version, notes="Bench")
                    ).confirmed_write_result
                    impact = setups.deletion_impact(created.id)
                    assert impact.allowed
                    setups.delete(
                        created.id,
                        DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation),
                    )
                    # The devices are no longer referenced by the deleted setup.
                    for device in (filter_device, camera):
                        current = equipment.deletion_impact(device.id)
                        equipment.delete(
                            device.id,
                            DeleteInput(expected_version=current.row_version, confirmation=current.confirmation),
                        )
                    return changed, list(notifications)

            def validate(outcome) -> None:
                changed, changes = outcome
                assert changed.notes == "Bench" and changed.row_version == 2
                assert changes.count(ChangeScope.EQUIPMENT) >= 7

            trial.measure(operation, validate=validate, check="setup CRUD and member notifications succeed", metrics=phases)
            return

        if label == "asset-edit":
            asset_id, _first, _second = _seed_asset(media, notifications)
            service = media.runtime.assets

            def operation():
                with _scope(trial):
                    started = time.perf_counter()
                    first = service.update(
                        asset_id, AssetPatch(expected_version=1, notes="Edited", frame_type="flat")
                    ).confirmed_write_result
                    phases["first_update_ms"] = (time.perf_counter() - started) * 1000
                    second_started = time.perf_counter()
                    second = service.update(
                        asset_id,
                        AssetPatch(expected_version=first.row_version, is_calibrated=True, role="intermediate"),
                    ).confirmed_write_result
                    phases["second_update_ms"] = (time.perf_counter() - second_started) * 1000
                    return second, list(notifications)

            def validate(outcome) -> None:
                value, changes = outcome
                assert value.notes == "Edited" and value.frame_type == "flat"
                assert value.is_calibrated is True and value.role == "intermediate"
                assert changes.count(ChangeScope.LIBRARY) == 2

            trial.measure(operation, validate=validate, check="asset edits preserve version and notifications", metrics=phases)
            return

        if label == "asset-frame-exclusion":
            asset_id, first, second = _seed_asset(media, notifications)
            service = media.runtime.assets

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
                assert changes.count(ChangeScope.LIBRARY) == 2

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
