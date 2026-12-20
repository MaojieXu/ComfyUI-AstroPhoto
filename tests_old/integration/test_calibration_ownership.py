"""Exercise import and calibration ownership against an isolated database."""

import asyncio
from io import BytesIO
from urllib.parse import urlencode
from uuid import uuid4

import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.assets.catalog import service as catalog
from astrophoto.assets.direct_imports.schemas import PreviewRequest
from astrophoto.core.errors import StorageError
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.equipment.trains.schemas import CreateTrain
from tests.integration.test_photography_library import capture_equipment, library_client, request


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


def test_import_candidates_http_filters_by_camera_and_pages_before_binding(tmp_path):
    """List eligible masters for a draft light collection through the import form's API."""
    async def exercise():
        async with library_client(tmp_path) as (browser, storage):
            camera, train = await capture_equipment(browser)
            other = await request(browser, "POST", "/equipment", 201, {
                "name": "Other camera", "equipment_type": "camera", "product_name": "Fixture",
            })
            dark = {"kind": "calibration_master", "master_type": "dark", "camera_id": camera}
            first = upload(storage, {**dark, "name": "Dark A"})
            second = upload(storage, {**dark, "name": "Dark B"})
            upload(storage, {**dark, "name": "Dark C", "camera_id": other["id"]})

            route = "/catalog/calibration-candidates"
            body = {"frame_type": "light", "equipment_train_id": train, "selected_master_ids": [first]}
            page = await request(browser, "POST", route + "?limit=1", 200, body)
            assert page["total"] == 2 and page["next"]
            item, = page["items"]
            assert (item["id"], item["name"], item["master_type"]) == (first, "Dark A", "dark")
            query = urlencode({"limit": 1, "after": page["next"]})
            last = await request(browser, "POST", route + "?" + query, 200, body)
            assert [row["id"] for row in last["items"]] == [second]
            assert last["total"] == 2 and last["next"] is None

            invalid = await request(browser, "POST", route, 422, {**body, "selected_master_names": ["Dark A"]})
            assert invalid["error"]["code"] == "INVALID_REQUEST"

    asyncio.run(exercise())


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
    other_flat = upload(runtime, {"kind": "calibration_master", "name": "Flat second", "master_type": "flat",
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
    catalog.edit_resource(runtime, "subframe_collection", group, {"equipment_train_id": second})
    assert candidates() == {dark, other_dark, other_flat}
    catalog.edit_resource(runtime, "subframe_collection", group, {"equipment_train_id": first})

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
