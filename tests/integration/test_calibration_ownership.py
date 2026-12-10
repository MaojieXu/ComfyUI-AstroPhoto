"""Exercise import and calibration ownership against an isolated database."""

from io import BytesIO
from uuid import uuid4

import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.assets.catalog import service as catalog
from astrophoto.assets.direct_imports.schemas import PreviewRequest
from astrophoto.core.errors import StorageError
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.equipment.trains.schemas import CreateTrain


@pytest.fixture
def runtime(tmp_path):
    result = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    yield result
    result.close()


def preview(runtime, fields):
    return runtime.direct_imports.preview(PreviewRequest.model_validate({
        "settings_revision": runtime.snapshot("test")["settings_revision"],
        "files": [{"name": fields["name"] + ".fit", "size_bytes": 3}], "catalog": fields,
    }))


def upload(runtime, fields):
    job = runtime.direct_imports.start(preview(runtime, fields)["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    assert runtime.direct_imports.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"
    return job.get("group_id") or entry["id"]


def test_candidates_follow_historical_identity_and_allow_rebinding(runtime):
    def camera(name):
        return runtime.equipment.create_equipment(CreateDevice(
            name=name, equipment_type="camera", product_name="Same model"))["id"]

    a, b = camera("A"), camera("B")
    first = runtime.optical_trains.create_train(CreateTrain(name="First", camera_id=a))["id"]
    second = runtime.optical_trains.create_train(CreateTrain(name="Second", camera_id=a))["id"]
    group = upload(runtime, {"kind": "subframe_collection", "name": "Lights",
                             "frame_type": "light", "equipment_train_id": first, "exposure_seconds": 120})
    dark = upload(runtime, {"kind": "calibration_master", "name": "Dark A", "master_type": "dark",
                            "camera_id": a, "exposure_seconds": 60})
    other_dark = upload(runtime, {"kind": "calibration_master", "name": "Dark A other",
                                  "master_type": "dark", "camera_id": a, "exposure_seconds": 300})
    upload(runtime, {"kind": "calibration_master", "name": "Dark B", "master_type": "dark", "camera_id": b})
    flat = upload(runtime, {"kind": "calibration_master", "name": "Flat first", "master_type": "flat",
                            "equipment_train_id": first})
    upload(runtime, {"kind": "calibration_master", "name": "Flat second", "master_type": "flat",
                     "equipment_train_id": second})

    def candidates():
        return {row["id"] for row in catalog.list_resources(runtime, "calibration_master", {
            "collection": group,
        })["items"]}

    expected = {dark, other_dark, flat}
    assert candidates() == expected
    assert {row["id"] for row in catalog.import_calibration_candidates(runtime, {
        "frame_type": "light", "equipment_train_id": first,
    }, {})["items"]} == expected
    with pytest.raises(StorageError, match="INVALID_REQUEST"):
        catalog.edit_resource(runtime, "subframe_collection", group, {"equipment_train_id": second})

    runtime.optical_trains.delete_train(first, runtime.optical_trains.deletion_impact(first)["token"])
    runtime.equipment.delete_equipment(a, runtime.equipment.deletion_impact(a)["token"])
    assert candidates() == expected
    for selected in (dark, other_dark):
        token = catalog.assign(runtime, group, [selected], preview=True)["confirmation_token"]
        catalog.assign(runtime, group, [selected], preview=False, confirmation_token=token)
        assert [row["id"] for row in catalog.list_masters(runtime, group)["items"]] == [selected]
    assert catalog.unbind(runtime, group, other_dark)["deleted"]
    assert candidates() == expected


@pytest.mark.parametrize("fields, missing_field", [
    ({"kind": "subframe_collection"}, "frame_type"),
    ({"kind": "subframe_collection", "frame_type": "dark"}, "camera_id"),
    ({"kind": "calibration_master", "master_type": "flat"}, "equipment_train_id"),
    ({"kind": "image_result", "asset_type": "master_frame"}, "master_type"),
])
def test_classified_import_requires_purpose_and_device(runtime, fields, missing_field):
    with pytest.raises(StorageError) as failure:
        preview(runtime, {"name": "Required", **fields})
    assert failure.value.details["field"] == missing_field


def test_incomplete_group_and_unclassified_capture_cannot_bypass_ownership(runtime):
    train = runtime.optical_trains.create_train(CreateTrain(name="No camera"))["id"]
    with pytest.raises(StorageError) as incomplete:
        preview(runtime, {"kind": "subframe_collection", "name": "Lights", "frame_type": "light",
                          "equipment_train_id": train})
    assert incomplete.value.details["field"] == "camera_id"
    with pytest.raises(StorageError) as unclassified:
        runtime.direct_imports.preview(PreviewRequest.model_validate({
            "settings_revision": runtime.snapshot("test")["settings_revision"],
            "files": [{"name": "light.fit", "size_bytes": 3}], "attributes": {"role": "raw"},
        }))
    assert unclassified.value.details["field"] == "catalog"


def test_video_and_result_import_without_equipment(runtime):
    upload(runtime, {"kind": "video", "name": "Video"})
    upload(runtime, {"kind": "image_result", "name": "Result"})
