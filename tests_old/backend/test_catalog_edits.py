"""Ownership, atomic edit impacts and calibration admission against isolated storage."""

from io import BytesIO
from uuid import uuid4

import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.assets.catalog import rules, service, writes
from astrophoto.core.errors import StorageError
from astrophoto.equipment.devices.schemas import CreateDevice, PatchDevice
from astrophoto.equipment.trains.schemas import CreateTrain, PatchTrain
from tests.integration.test_calibration_ownership import preview, upload


@pytest.mark.parametrize("change", [{"master_type": "bias"}, {"camera": "B"}, {"gain": 100}])
def test_upload_rechecks_master_role_and_identity_not_parameters(library, change):
    runtime, cameras, groups = library
    selected = master(runtime, "dark", "Dark", camera_id=cameras[0])
    info = preview(runtime, {"kind": "subframe_collection", "name": "Pending", "frame_type": "light",
                            "equipment_train_id": groups[0], "master_ids": [selected]})
    job = runtime.direct_imports.start(info["preview_id"], str(uuid4()))
    service.edit_resource(runtime, "image_result", selected, change)
    ident = job["entries"][0]["id"]
    runtime.direct_imports.put(job["id"], ident, 3, BytesIO(b"fit").read)
    status = runtime.direct_imports.status(job["id"])
    assert status["phase"] == "completed" and runtime.assets.resolve_asset(ident).read_bytes() == b"fit"
    if "gain" in change:
        assert links(runtime, job["group_id"]) == {"Dark"} and not status.get("binding_error")
    else:
        assert not links(runtime, job["group_id"])
        assert status["binding_error"]["code"] == "REVISION_CONFLICT"


def test_no_group_capture_mutation_without_confirmed_edit(library):
    runtime, cameras, groups = library
    selected = master(runtime, "dark", "Dark", camera_id=cameras[0])
    key = light(runtime, groups[0], [selected])
    assert not hasattr(service, "update_collection_capture")
    with pytest.raises(StorageError, match="INVALID_REQUEST"), runtime.db.session(transaction="write") as session:
        service.update_resource(session, "subframe_collection", key, {"frame_type": "bias"}, None)
    assert links(runtime, key) == {"Dark"}


@pytest.fixture
def library(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        devices = runtime.equipment
        trains = runtime.optical_trains
        cameras = [devices.create_equipment(CreateDevice(name=name, equipment_type="camera", product_name="Mono"))["id"]
                   for name in ("A", "B")]
        groups = [trains.create_train(CreateTrain(name=name, camera_id=cameras[index]))["id"]
                  for name, index in (("One", 0), ("Two", 0), ("Three", 1))]
        yield runtime, cameras, groups
    finally:
        runtime.close()


def master(runtime, purpose, name, **fields):
    return upload(runtime, {"kind": "calibration_master", "name": name, "master_type": purpose, **fields})


def light(runtime, group, masters, name="Lights"):
    return upload(runtime, {"kind": "subframe_collection", "name": name, "frame_type": "light",
                            "equipment_train_id": group, "master_ids": masters})


def links(runtime, key):
    return {row["name"] for row in service.list_masters(runtime, key)["items"]}


@pytest.mark.parametrize("destination, retained", [(1, {"Dark", "Bias"}), (2, set())])
def test_move_collection_requires_exact_effect(library, destination, retained):
    runtime, cameras, groups = library
    dark = master(runtime, "dark", "Dark", camera_id=cameras[0], exposure_seconds=60)
    bias = master(runtime, "bias", "Bias", camera_id=cameras[0])
    flat = master(runtime, "flat", "Flat", equipment_train_id=groups[0])
    key = light(runtime, groups[0], [dark, bias, flat])
    args = runtime, "subframe_collection", key
    runtime.equipment.update(cameras[0], PatchDevice(name="Renamed", pixel_size_um=3.76))
    current = service.edit_resource(*args, {"gain": 0, "exposure_seconds": 300})
    assert current["camera_snapshot"]["name"] == "A"
    patch = {"equipment_train_id": groups[destination]}
    impact = service.preview_edit(*args, patch)
    assert {row["name"] for row in impact["keep"]} == retained
    assert links(runtime, key) == {"Dark", "Bias", "Flat"}
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        service.edit_resource(*args, patch)
    token = impact["confirmation_token"]
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        service.edit_resource(*args, {**patch, "gain": 5, "confirmation_token": token})
    assert links(runtime, key) == {"Dark", "Bias", "Flat"}
    updated = service.edit_resource(*args, {**patch, "confirmation_token": token})
    assert updated["id"] == key and updated["equipment_train_id"] == groups[destination]
    assert links(runtime, key) == retained
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        service.edit_resource(*args, {**patch, "confirmation_token": token})


def test_shared_master_reverse_lookup_and_changed_edges(library):
    runtime, cameras, groups = library
    bias = master(runtime, "bias", "Shared", camera_id=cameras[0])
    dark = master(runtime, "dark", "Existing", camera_id=cameras[0])
    first = light(runtime, groups[0], [bias, dark], "First")
    second = light(runtime, groups[1], [bias], "Second")
    args = runtime, "image_result", bias
    patch = {"master_type": "dark"}
    impact = service.preview_edit(*args, patch)
    assert {row["collection"] for row in impact["detach"]} == {"First", "Second"}
    assert links(runtime, first) == {"Shared", "Existing"}
    service.unbind(runtime, second, bias)
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        service.edit_resource(*args, {**patch, "confirmation_token": impact["confirmation_token"]})
    current = service.preview_edit(*args, patch)
    updated = service.edit_resource(*args, {**patch, "confirmation_token": current["confirmation_token"]})
    assert updated["master_type"] == "dark"
    assert links(runtime, first) == {"Existing"}
    assert not links(runtime, second)


def test_device_mismatch_cannot_bypass_candidates(library):
    runtime, cameras, groups = library
    valid = master(runtime, "bias", "Bias", camera_id=cameras[0])
    dark = master(runtime, "dark", "Wrong", camera_id=cameras[1])
    flat = master(runtime, "flat", "Other", equipment_train_id=groups[1])
    key = light(runtime, groups[0], [])
    for ident, name in ((dark, "Wrong"), (flat, "Other")):
        with pytest.raises(StorageError, match="INVALID_CALIBRATION_MASTER"):
            service.assign(runtime, key, [valid, ident], preview=True)
        with pytest.raises(StorageError, match="INVALID_CALIBRATION_MASTER"):
            service.named_binding(runtime, "Lights", [name], preview=True)
        batch = service.batch_bindings(runtime, [key], ident, "bind", preview=True)
        assert batch["items"][0]["error"] == "INVALID_CALIBRATION_MASTER"
        with pytest.raises(StorageError, match="INVALID_CALIBRATION_MASTER"):
            preview(runtime, {"kind": "subframe_collection", "name": "Wrong import", "frame_type": "light",
                              "equipment_train_id": groups[0], "master_ids": [ident]})
    assert not links(runtime, key)


@pytest.mark.parametrize("frame,allowed", [
    ("light", {"dark", "flat", "bias"}), ("flat", {"bias", "dark_flat"}),
    ("dark", {"bias"}), ("dark_flat", {"bias"}), ("bias", set()), ("unknown", set()),
])
@pytest.mark.parametrize("purpose", ["dark", "bias", "flat", "dark_flat"])
def test_capture_identity_matrix(frame, allowed, purpose):
    fields = {"frame_type": frame, "equipment_snapshot": {"id": "group", "camera_id": "camera"}}
    assert (rules.binding_issue(fields, purpose, {"id": "group"}, {"id": "camera"}) is None) == (purpose in allowed)
    assert rules.binding_issue(fields, purpose, {"id": "different"}, {"id": "other"}) is not None


def test_replace_during_move_rolls_back_after_detach(library, monkeypatch):
    runtime, cameras, groups = library
    first = master(runtime, "flat", "First", equipment_train_id=groups[0])
    second = master(runtime, "flat", "Second", equipment_train_id=groups[1])
    key = light(runtime, groups[0], [first])
    args = runtime, "subframe_collection", key
    patch = {"equipment_train_id": groups[1], "master_names": ["Second"]}
    impact = service.preview_edit(*args, patch)
    assert [row["name"] for row in impact["attach"]] == ["Second"]
    patch["confirmation_token"] = impact["confirmation_token"]

    def reject(*args):
        raise StorageError("INVALID_LIBRARY_REFERENCE")

    with monkeypatch.context() as context:
        context.setattr(writes, "add_bindings", reject)
        with pytest.raises(StorageError, match="INVALID_LIBRARY_REFERENCE"):
            service.edit_resource(*args, patch)
    assert links(runtime, key) == {"First"}
    assert service.get_resource(*args, detail=True, bindings=True)["equipment_train_id"] == groups[0]
    result = service.edit_resource(*args, patch)
    assert result["master_ids"] == [second]
    assert links(runtime, key) == {"Second"}


def test_flat_and_dark_to_light_and_parameters_are_advisory(library):
    runtime, cameras, groups = library
    dark_flat = master(runtime, "dark_flat", "DF", camera_id=cameras[0], gain=0)
    flat = upload(runtime, {"kind": "subframe_collection", "frame_type": "flat", "name": "Flats",
                            "equipment_train_id": groups[0], "master_ids": [dark_flat]})
    for key, value in {"iso": 100, "gain": 2, "offset": 0, "binning": "2", "exposure_seconds": 180,
                       "temperature_c": -15, "readout_mode": "test"}.items():
        service.edit_resource(runtime, "subframe_collection", flat, {key: value})
        assert links(runtime, flat) == {"DF"}
    dark = upload(runtime, {"kind": "subframe_collection", "frame_type": "dark", "name": "Darks",
                            "camera_id": cameras[0]})
    args = runtime, "subframe_collection", dark
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        service.edit_resource(*args, {"frame_type": "light"})
    assert service.edit_resource(*args, {"frame_type": "light", "equipment_group": "One"})["camera_id"] == cameras[0]


def test_equipment_event_only_for_actual_committed_edits(library):
    runtime, cameras, groups = library
    events = []
    runtime.db.on_equipment_changed = lambda: events.append("equipment")
    runtime.db.on_library_changed = lambda: events.append("library")
    runtime.equipment.update(cameras[0], PatchDevice(notes="edited"))
    runtime.equipment.update(cameras[0], PatchDevice(notes="edited"))
    with pytest.raises(StorageError):
        runtime.equipment.update(cameras[1], PatchDevice(name="A"))
    assert events == ["equipment"]


def test_used_train_and_pending_import(library):
    runtime, cameras, groups = library
    trains = runtime.optical_trains
    light(runtime, groups[0], [])
    assert trains.get_train(groups[0])["has_capture_references"]
    with pytest.raises(StorageError) as exc:
        trains.update(groups[0], PatchTrain(camera_id=cameras[1]))
    assert exc.value.details["reason"] == "save_as_required"
    trains.update(groups[0], PatchTrain(notes="safe"))
    assert trains.update(groups[0], PatchTrain(notes="safe"))["changed"] == []
    assert trains.get_train(groups[0])["row_version"] == 2
    info = preview(runtime, {"kind": "subframe_collection", "name": "Pending",
                            "frame_type": "light", "equipment_train_id": groups[1]})
    job = runtime.direct_imports.start(info["preview_id"], str(uuid4()))
    edited = trains.update(groups[1], PatchTrain(camera_id=cameras[1]))
    assert edited["after"]["id"] == groups[1] and edited["after"]["camera_id"] == cameras[1]
    entry = job["entries"][0]
    try:
        result = runtime.direct_imports.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    except StorageError as exc:
        assert exc.code == "REVISION_CONFLICT"
    else:
        assert result["status"] == "failed" and "REVISION_CONFLICT" in str(result)
    assert not trains.get_train(groups[1])["has_capture_references"]
