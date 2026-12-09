from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from uuid import uuid4

import pytest

from astrophoto.core.errors import FailureEvidence, StorageError
from astrophoto.database.equipment_models import Equipment
from astrophoto.equipment.devices import writes as device_writes
from astrophoto.equipment.devices.schemas import CreateDevice, PatchDevice
from astrophoto.equipment.trains import selections
from astrophoto.equipment.trains.schemas import CreateTrain, PatchTrain
from astrophoto.app import AstroPhotoRuntime


@pytest.fixture
def runtime(tmp_path):
    storage = AstroPhotoRuntime.initialize(tmp_path / "astrodata", {})
    try:
        yield storage
    finally:
        storage.operations.pool.shutdown(wait=True)


def test_concurrent_duplicate_device_writes_keep_one_record(runtime):
    barrier = Barrier(2)

    def create():
        barrier.wait()
        try:
            return runtime.equipment.create_equipment(CreateDevice(
                equipment_type="camera", name="Shared name", product_name="Camera",
            ))
        except StorageError as exc:
            assert exc.details == {"fields": {"name": "duplicate"}}
            assert exc.diagnostic == FailureEvidence("create_equipment", "duplicate_resource")
            return None

    with ThreadPoolExecutor(2) as pool:
        attempts = [pool.submit(create) for _ in range(2)]
        items = [attempt.result(timeout=5) for attempt in attempts]
    assert items.count(None) == 1
    assert runtime.equipment.list_equipment()["total"] == 1


def test_archived_component_can_be_retained_but_not_added(runtime):
    camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="C"))
    train = runtime.optical_trains.create_train(CreateTrain(name="Test", camera_id=camera["id"]))
    runtime.equipment.set_archived(camera["id"], True)
    retained = runtime.optical_trains.update_train(train["id"], PatchTrain(
        name="Test", camera_id=camera["id"],
    ))
    assert retained["camera_id"] == camera["id"]
    removed = runtime.optical_trains.update_train(train["id"], PatchTrain(
        name="Test", camera_id=None,
    ))
    assert removed["camera_id"] is None
    with pytest.raises(StorageError):
        runtime.optical_trains.update_train(train["id"], PatchTrain(
            name="Test", camera_id=camera["id"],
        ))


def test_named_member_resolution_and_validation_share_the_train_write(runtime, monkeypatch):
    camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Original", product_name="C"))
    resolved, release, rename_started, renamed = Event(), Event(), Event(), Event()
    by_names = selections.by_names

    def hold_after_lookup(session, names):
        rows = by_names(session, names)
        resolved.set()
        assert release.wait(timeout=5)
        return rows

    def rename():
        rename_started.set()
        runtime.equipment.update_equipment(camera["id"], PatchDevice(name="New"))
        renamed.set()

    with monkeypatch.context() as patch, ThreadPoolExecutor(2) as pool:
        patch.setattr(selections, "by_names", hold_after_lookup)
        creating = pool.submit(runtime.optical_trains.create_train, CreateTrain(name="Train", camera_name="Original"))
        try:
            assert resolved.wait(timeout=5)
            updating = pool.submit(rename)
            assert rename_started.wait(timeout=5)
            assert not renamed.wait(timeout=0.1)
        finally:
            release.set()
        assert creating.result(timeout=5)["camera_id"] == camera["id"]
        updating.result(timeout=5)
    with pytest.raises(StorageError) as failed:
        runtime.optical_trains.create_train(CreateTrain(name="Another train", camera_name="Original"))
    assert failed.value.details["fields"] == {"camera_name": "missing_equipment"}
    assert failed.value.diagnostic == FailureEvidence("resolve_train_members", "lookup_missing")


def test_equipment_changes_record_the_stage_that_observed_the_failure(runtime):
    camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="C"))
    with pytest.raises(StorageError) as missing:
        runtime.equipment.get_equipment(str(uuid4()))
    assert missing.value.diagnostic == FailureEvidence("resolve_device", "lookup_missing")
    with pytest.raises(StorageError) as unresolved_name:
        runtime.equipment.resolve_name("Absent camera")
    assert unresolved_name.value.diagnostic == FailureEvidence("resolve_device_name", "lookup_missing")
    with runtime.db.session(transaction="write") as session:
        stale = session.get(Equipment, camera["id"])
        session.expunge(stale)
    runtime.equipment.update_equipment(camera["id"], PatchDevice(notes="Second window"))
    with runtime.db.session(transaction="write") as session:
        with pytest.raises(StorageError) as conflict:
            device_writes.patch(session, stale, PatchDevice(notes="Stale window"))
    assert conflict.value.code == "EQUIPMENT_VERSION_CONFLICT"
    assert conflict.value.diagnostic == FailureEvidence("apply_device_change", "revision_mismatch")


def test_deleted_train_changes_report_the_observed_state(runtime):
    camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="C"))
    train = runtime.optical_trains.create_train(CreateTrain(name="Train", camera_id=camera["id"]))
    runtime.optical_trains.delete_train(train["id"], runtime.optical_trains.deletion_impact(train["id"])["token"])
    with pytest.raises(StorageError) as archived_change:
        runtime.optical_trains.update_train(train["id"], PatchTrain(name="Renamed"))
    assert archived_change.value.diagnostic == FailureEvidence("apply_train_change", "state_conflict")
    with pytest.raises(StorageError) as resolved_name:
        runtime.optical_trains.resolve_name("Train")
    assert resolved_name.value.diagnostic == FailureEvidence("resolve_train_name", "lookup_missing")
