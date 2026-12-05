from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.equipment.devices import presets
from astrophoto.equipment.devices.schemas import CaptureFields, CreateDevice, PatchDevice
from astrophoto.storage.runtime import StorageRuntime


@pytest.fixture
def runtime(tmp_path):
    result = StorageRuntime.initialize(tmp_path / "data", {})
    yield result
    result.close()


def camera(runtime):
    return runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="C",
                                                            sensor_model="CMOS", pixel_size_um=3.76))


def test_device_fields_and_presets_lifecycle(runtime):
    device = camera(runtime)
    assert device["sensor_model"] == "CMOS" and device["pixel_size_um"] == 3.76
    assert runtime.equipment.update_equipment(device["id"], PatchDevice(pixel_size_um=None))["pixel_size_um"] is None
    first = runtime.equipment.create_preset(device["id"], CaptureFields(gain=100, temperature_c=-10))
    same = runtime.equipment.create_preset(device["id"], CaptureFields(gain=100, temperature_c=-9))
    distinct = runtime.equipment.create_preset(device["id"], CaptureFields(gain=100, temperature_c=-8.9))
    unknown = runtime.equipment.create_preset(device["id"], CaptureFields(gain=100))
    assert first["created"] and not same["created"] and first["preset"]["id"] == same["preset"]["id"]
    assert distinct["created"] and unknown["created"]
    runtime.equipment.delete_preset(device["id"], first["preset"]["id"],
                                    runtime.equipment.preset_deletion_impact(device["id"], first["preset"]["id"])["token"])
    assert runtime.equipment.create_preset(device["id"], CaptureFields(gain=100, temperature_c=-10))["created"]
    runtime.equipment.delete_equipment(device["id"], runtime.equipment.deletion_impact(device["id"])["token"])
    with runtime.db.session(transaction="read") as session:
        from astrophoto.database.equipment_models import CameraPreset
        assert session.query(CameraPreset).count() == 0


def test_automatic_default_binning_and_concurrent_dedup(runtime):
    device = camera(runtime)
    with runtime.db.session(transaction="write") as session:
        assert presets.collect(session, device["id"], {}, automatic=True) == (None, False)
        assert presets.collect(session, device["id"], {"binning": "1"}, automatic=True) == (None, False)
        assert presets.collect(session, device["id"], {"binning": "1"}, automatic=True, binning_confirmed=True)[1]
    barrier = Barrier(2)
    def create():
        barrier.wait()
        return runtime.equipment.create_preset(device["id"], CaptureFields(gain=5))["created"]
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: create(), range(2))) == [False, True]
    with pytest.raises(StorageError):
        runtime.equipment.create_preset(device["id"], CaptureFields())


def test_deletion_impact_rechecked_and_name_updates_are_transactional(runtime):
    device = camera(runtime)
    assert runtime.equipment.resolve_name("camera")["id"] == device["id"]
    result = runtime.equipment.update_by_name("CAMERA", PatchDevice(name="Renamed", notes="new"))
    assert result["before"]["name"] == "Camera" and result["after"]["name"] == "Renamed"
    assert result["changed"] == ["name", "notes"] and result["cleared"] == []
    cleared = runtime.equipment.update_by_name("Renamed", PatchDevice(notes=None))
    assert cleared["changed"] == ["notes"] and cleared["cleared"] == ["notes"]
    receipt = runtime.equipment.deletion_impact(device["id"])
    assert receipt["target"]["id"] == device["id"] and not receipt["references"]["presets"]
    preset = runtime.equipment.create_preset(device["id"], CaptureFields(gain=42))["preset"]
    with pytest.raises(StorageError) as conflict:
        runtime.equipment.delete_equipment(device["id"], receipt["token"])
    assert conflict.value.code == "REVISION_CONFLICT"
    current = runtime.equipment.deletion_impact(device["id"])
    assert current["references"]["presets"][0]["id"] == preset["id"]
    preset_impact = runtime.equipment.preset_deletion_impact(device["id"], preset["id"])
    assert preset_impact["target"]["gain"] == 42
    runtime.equipment.delete_preset(device["id"], preset["id"], preset_impact["token"])
    runtime.equipment.delete_equipment(device["id"], runtime.equipment.deletion_impact(device["id"])["token"])


def test_train_impact_changes_when_member_changes(runtime):
    from astrophoto.equipment.trains.schemas import CreateTrain, PatchTrain

    device = camera(runtime)
    train = runtime.optical_trains.create_train(CreateTrain(name="Group", camera_id=device["id"]))
    result = runtime.optical_trains.update_by_name("group", PatchTrain(notes="updated"))
    assert result["before"]["notes"] is None and result["after"]["notes"] == "updated"
    assert result["changed"] == ["notes"] and result["cleared"] == []
    receipt = runtime.equipment.deletion_impact(device["id"])
    assert receipt["references"]["trains"][0]["id"] == train["id"]
    changed = runtime.optical_trains.update_by_name("Group", PatchTrain(camera_id=None))
    assert changed["changed"] == ["camera"] and changed["cleared"] == ["camera"]
    with pytest.raises(StorageError) as conflict:
        runtime.equipment.delete_equipment(device["id"], receipt["token"])
    assert conflict.value.code == "REVISION_CONFLICT"
    token = runtime.optical_trains.deletion_impact(train["id"])["token"]
    runtime.optical_trains.delete_train(train["id"], token)


def test_deleted_trains_are_not_shown_as_device_impact_but_are_detached(runtime):
    from astrophoto.equipment.trains.schemas import CreateTrain

    device = camera(runtime)
    removed = runtime.optical_trains.create_train(CreateTrain(name="Removed", camera_id=device["id"]))
    archived = runtime.optical_trains.create_train(CreateTrain(name="Archived", camera_id=device["id"]))
    runtime.optical_trains.set_archived(archived["id"], True)
    runtime.optical_trains.delete_train(removed["id"], runtime.optical_trains.deletion_impact(removed["id"])["token"])
    receipt = runtime.equipment.deletion_impact(device["id"])
    assert [item["id"] for item in receipt["references"]["trains"]] == [archived["id"]]
    assert [item["train_id"] for item in receipt["target"]["usage_summary"]] == [archived["id"]]
    runtime.equipment.delete_equipment(device["id"], receipt["token"])
    assert runtime.optical_trains.get_train(removed["id"])["camera_id"] is None
    assert runtime.optical_trains.get_train(archived["id"])["camera_id"] is None
