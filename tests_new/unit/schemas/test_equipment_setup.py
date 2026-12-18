import pytest
from pydantic import MISSING, ValidationError

from astrophoto_new.schemas.equipment_setup import SetupAvailability, SetupComponent, SetupCreate, SetupDetail, SetupPatch

CAMERA = 1
A = 2
B = 3


def test_camera_only_setup_and_explicit_clears():
    setup = SetupCreate(name="Night", camera_id=CAMERA)
    assert setup.primary_optics_id is None and setup.notes is None
    assert setup.optical_accessory_ids == setup.filter_ids == setup.other_ids == []
    patch = SetupPatch(expected_version=2, filter_ids=[], primary_optics_id=None)
    assert patch.camera_id is MISSING and patch.other_ids is MISSING
    assert patch.model_dump() == {"expected_version": 2, "filter_ids": [], "primary_optics_id": None}


def test_member_order_and_duplicates_reach_the_service_unchanged():
    setup = SetupCreate(name="Night", camera_id=CAMERA, optical_accessory_ids=[B, A, B])
    assert setup.optical_accessory_ids == [B, A, B]


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"camera_id": None},
        {"camera_id": str(CAMERA)},
        {"camera_id": CAMERA, "filter_ids": None},
        {"camera_id": CAMERA, "status": "active"},
    ],
)
def test_create_requires_a_single_valid_camera(fields):
    with pytest.raises(ValidationError):
        SetupCreate(name="Night", **fields)


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"camera_id": None},
        {"camera_id": [CAMERA]},
        {"other_ids": [None]},
        {"filter_ids": None},
        {"filter_ids": ["x"]},
        {"optical_accessory_ids": None},
    ],
)
def test_invalid_setup_patch(fields):
    with pytest.raises(ValidationError):
        SetupPatch(expected_version=1, **fields)


def test_availability_separates_warnings_from_blockers():
    warning = {"code": "filter_inactive", "equipment_id": B}
    own = {"code": "setup_inactive", "equipment_id": None}
    camera = {"code": "camera_inactive", "equipment_id": CAMERA}
    assert SetupAvailability(available=True, blockers=[], warnings=[warning]).available
    blocked = SetupAvailability(available=False, blockers=[own, camera], warnings=[warning])
    assert [item.equipment_id for item in blocked.blockers] == [None, CAMERA]
    for invalid in (warning, {**camera, "equipment_id": None}, {**own, "equipment_id": CAMERA}):
        with pytest.raises(ValidationError):
            SetupAvailability(available=False, blockers=[invalid], warnings=[])
    with pytest.raises(ValidationError):
        SetupAvailability(available=True, blockers=[camera], warnings=[])
    with pytest.raises(ValidationError):
        SetupAvailability(available=True, blockers=[], warnings=[camera])


def test_detail_has_ordered_component_ids_and_no_internal_member_fields():
    base = {"status": "active", "row_version": 1}
    components = [
        {
            "role": role,
            "position": pos,
            "equipment": {**base, "id": key, "name": name, "equipment_type": role, "product_name": name, "name_key": name.lower()},
        }
        for role, pos, key, name in [("camera", 0, CAMERA, "Main"), ("optical_accessory", 0, B, "B"), ("optical_accessory", 1, A, "A")]
    ]
    stamp = "2026-12-18T09:00:00.000000Z"
    detail = SetupDetail(
        **base,
        id=4,
        name="Night",
        notes=None,
        created_at_utc=stamp,
        updated_at_utc=stamp,
        has_capture_references=False,
        summary={"camera": "Main", "primary_optics": None, "accessories": ["B", "A"], "filters": [], "others": []},
        availability={"available": True, "blockers": [], "warnings": []},
        components=components,
    )
    assert [item.equipment.id for item in detail.components] == [CAMERA, B, A]
    assert "name_key" not in detail.model_dump()["components"][0]["equipment"]
    with pytest.raises(ValidationError):
        SetupComponent.model_validate({**components[0], "position": -1})
