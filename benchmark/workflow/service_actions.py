"""Production service write flows, transactions and change notifications."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

from astrophoto_new.database import ChangeScope
from astrophoto_new.database.models import Asset, ManagedFile
from astrophoto_new.schemas.assets import AssetPatch, FramePatch, RelationQuery
from astrophoto_new.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto_new.schemas.equipment_common import DeleteInput
from astrophoto_new.schemas.equipment_setup import SetupCreate, SetupPatch
from astrophoto_new.schemas.organization import ConfirmDelete
from astrophoto_new.schemas.projects import AddAssets, FolderCreate, ProjectCreate, Version
from astrophoto_new.services.equipment.devices import EquipmentService
from astrophoto_new.services.equipment.setups import EquipmentSetupService
from astrophoto_new.services.equipment.tokens import EquipmentTokens
from astrophoto_new.services.projects import ProjectService
from astrophoto_new.database.models import Equipment, EquipmentSetup, EquipmentSetupMember
from benchmark.support.media import create_media
from benchmark.support.scenario import Scenario, ScenarioContext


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
        projects = ProjectService(media.database, media.runtime.assets.tokens)
        phases: dict[str, int | float] = {}

        if label == "equipment-crud":

            def operation():
                with _scope(trial):
                    started = time.perf_counter()
                    created = equipment.create(EquipmentCreate(name="Bench Camera", product_name="ASI", equipment_type="camera")).result
                    phases["create_ms"] = (time.perf_counter() - started) * 1000
                    updated_at = time.perf_counter()
                    updated = equipment.update(created.id, EquipmentPatch(expected_version=created.row_version, notes="Bench")).result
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
                    camera = equipment.create(EquipmentCreate(name="Setup Camera", product_name="ASI", equipment_type="camera")).result
                    filter_device = equipment.create(
                        EquipmentCreate(name="Setup Filter", product_name="7nm", equipment_type="filter")
                    ).result
                    started = time.perf_counter()
                    created = setups.create(SetupCreate(name="Bench Setup", camera_id=camera.id, filter_ids=[filter_device.id])).result
                    phases["create_ms"] = (time.perf_counter() - started) * 1000
                    changed = setups.update(created.id, SetupPatch(expected_version=created.row_version, notes="Bench")).result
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
                    first = service.update(asset_id, AssetPatch(expected_version=1, notes="Edited", frame_type="flat")).result
                    phases["first_update_ms"] = (time.perf_counter() - started) * 1000
                    second_started = time.perf_counter()
                    second = service.update(
                        asset_id,
                        AssetPatch(expected_version=first.row_version, is_calibrated=True, role="intermediate"),
                    ).result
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
                    changed = service.set_frame_excluded(asset_id, first, FramePatch(expected_version=1, excluded=True)).result
                    phases["exclude_ms"] = (time.perf_counter() - started) * 1000
                    restored = service.set_frame_excluded(
                        asset_id, second, FramePatch(expected_version=changed.row_version, excluded=True)
                    ).result
                    return changed, restored, list(notifications)

            def validate(outcome) -> None:
                changed, restored, changes = outcome
                assert changed.excluded_count == 1 and restored.excluded_count == 2
                assert changes.count(ChangeScope.LIBRARY) == 2

            trial.measure(operation, validate=validate, check="frame exclusion updates counts and versions", metrics=phases)
            return

        if label == "project-reference":
            asset_id, _first, _second = _seed_asset(media, notifications)

            def operation():
                with _scope(trial):
                    started = time.perf_counter()
                    project = projects.create(ProjectCreate(name="Bench Project")).result
                    child = projects.folder_create(
                        project.id,
                        FolderCreate(
                            expected_version=project.row_version,
                            parent_id=project.root_folder_id,
                            name="Bench Folder",
                        ),
                    ).result
                    # Refresh because folder creation bumped the project row version.
                    project = projects.get(project.id)
                    in_root = projects.add_assets(
                        project.id,
                        project.root_folder_id,
                        AddAssets(expected_version=project.row_version, asset_ids=[asset_id]),
                    ).result
                    in_child = projects.add_assets(
                        project.id,
                        child.folder_id,
                        AddAssets(expected_version=in_root.row_version, asset_ids=[asset_id]),
                    ).result
                    references = media.runtime.assets.references(asset_id, RelationQuery(relation="project", limit=50))
                    phases["reference_count"] = references.total
                    removed_child = projects.remove_asset(
                        project.id,
                        child.folder_id,
                        asset_id,
                        Version(expected_version=in_child.row_version),
                    ).result
                    removed_root = projects.remove_asset(
                        project.id,
                        project.root_folder_id,
                        asset_id,
                        Version(expected_version=removed_child.row_version),
                    ).result
                    projects.delete(
                        project.id,
                        ConfirmDelete(expected_version=removed_root.row_version, confirmed=True),
                    )
                    phases["total_ms"] = (time.perf_counter() - started) * 1000
                    return references.total, list(notifications)

            def validate(outcome) -> None:
                total, changes = outcome
                assert total == 2 and changes.count(ChangeScope.LIBRARY) == 7

            trial.measure(operation, validate=validate, check="project positions keep asset row version", metrics=phases)
            return

        raise AssertionError(label)
    finally:
        media.close()


def run(context: ScenarioContext) -> None:
    artifact_root = (Path(__file__).resolve().parents[2] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    variants = (
        "equipment-crud",
        "setup-crud",
        "asset-edit",
        "asset-frame-exclusion",
        "project-reference",
    )
    if context.mode == "trace":
        variants = ("project-reference",)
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
        description="Equipment/setup CRUD, asset edit/exclusion, project references through production services.",
        owner="benchmark/workflow",
        entry="benchmark/workflow/service_actions.py",
        runner=run,
        scales={"smoke": {}, "standard": {}},
        tags=("service", "crud", "notifications", "transaction", "v18"),
    ),
)
