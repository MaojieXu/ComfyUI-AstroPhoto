from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from uuid import uuid4

import pytest

from astrophoto.core.errors import FailureEvidence, StorageError
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.equipment.trains import selections
from astrophoto.equipment.trains.schemas import CreateTrain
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


def test_named_member_resolution_and_validation_share_the_train_write(runtime, monkeypatch):
    camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Original", product_name="C"))
    initial_token = runtime.equipment.deletion_impact(camera["id"])["token"]
    resolved, release, deletion_started, deleted = Event(), Event(), Event(), Event()
    by_names = selections.by_names

    def hold_after_lookup(session, names):
        rows = by_names(session, names)
        resolved.set()
        assert release.wait(timeout=5)
        return rows

    def delete():
        deletion_started.set()
        try:
            runtime.equipment.delete_equipment(camera["id"], initial_token)
        finally:
            deleted.set()

    with monkeypatch.context() as patch, ThreadPoolExecutor(2) as pool:
        patch.setattr(selections, "by_names", hold_after_lookup)
        creating = pool.submit(runtime.optical_trains.create_train, CreateTrain(name="Train", camera_name="Original"))
        try:
            assert resolved.wait(timeout=5)
            updating = pool.submit(delete)
            assert deletion_started.wait(timeout=5)
            assert not deleted.wait(timeout=0.1)
        finally:
            release.set()
        assert creating.result(timeout=5)["camera_id"] == camera["id"]
        with pytest.raises(StorageError, match="REVISION_CONFLICT"):
            updating.result(timeout=5)
    assert runtime.optical_trains.get_train(creating.result()["id"])["camera_id"] == camera["id"]
    impact = runtime.equipment.deletion_impact(camera["id"])
    runtime.equipment.delete_equipment(camera["id"], impact["token"])
    assert runtime.optical_trains.get_train(creating.result()["id"])["camera_id"] is None
    with pytest.raises(StorageError) as failed:
        runtime.optical_trains.create_train(CreateTrain(name="Another train", camera_name="Original"))
    assert failed.value.details["fields"] == {"camera_name": "missing_equipment"}
    assert failed.value.diagnostic == FailureEvidence("resolve_train_members", "lookup_missing")


def test_equipment_changes_record_the_stage_that_observed_the_failure(runtime):
    with pytest.raises(StorageError) as missing:
        runtime.equipment.get_equipment(str(uuid4()))
    assert missing.value.diagnostic == FailureEvidence("resolve_device", "lookup_missing")
    with pytest.raises(StorageError) as unresolved_name:
        runtime.equipment.resolve_name("Absent camera")
    assert unresolved_name.value.diagnostic == FailureEvidence("resolve_device_name", "lookup_missing")


def test_deleted_train_changes_report_the_observed_state(runtime):
    camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="C"))
    train = runtime.optical_trains.create_train(CreateTrain(name="Train", camera_id=camera["id"]))
    runtime.optical_trains.delete_train(train["id"], runtime.optical_trains.deletion_impact(train["id"])["token"])
    with pytest.raises(StorageError) as deleted_lookup:
        runtime.optical_trains.get_train(train["id"])
    assert deleted_lookup.value.code == "TRAIN_NOT_FOUND"
    with pytest.raises(StorageError) as resolved_name:
        runtime.optical_trains.resolve_name("Train")
    assert resolved_name.value.diagnostic == FailureEvidence("resolve_train_name", "lookup_missing")
