import pytest
from pydantic import MISSING, ValidationError

from astrophoto.schemas.equipment import EquipmentCreate, EquipmentDetail, EquipmentPatch, EquipmentSummary

MINIMAL = {"equipment_type": "camera", "name": "Main", "product_name": "ASI2600"}
SUMMARY = {**MINIMAL, "id": 1, "status": "active", "row_version": 1}


@pytest.mark.parametrize("invalid_profile_version", [1.5, True])
def test_equipment_patch_rejects_non_integer_versions(invalid_profile_version):
    with pytest.raises(ValidationError):
        EquipmentPatch(expected_version=invalid_profile_version, notes="Changed")


@pytest.mark.parametrize("kind", ["camera", "filter", "optical_accessory", "primary_optics", "other"])
def test_minimal_profile_and_camera_only_specs(kind):
    fields = {**MINIMAL, "equipment_type": kind}
    assert EquipmentCreate.model_validate(fields).specifications is MISSING
    if kind != "camera":
        for specs in ({}, {"cfa_pattern": "Mono"}):
            with pytest.raises(ValidationError):
                EquipmentCreate(**fields, specifications=specs)


@pytest.mark.parametrize("pattern", ["Mono", "RGGB", "BGGR", "GRBG", "GBRG", "X-Trans", "other"])
def test_camera_patterns(pattern):
    item = EquipmentCreate(**MINIMAL, specifications={"cfa_pattern": pattern})
    assert item.model_dump()["specifications"] == {"cfa_pattern": pattern}


@pytest.mark.parametrize(
    "field", ["id", "status", "row_version", "name_key", "created_at_utc", "updated_at_utc", "first_used_at_utc", "has_capture_references"]
)
def test_server_fields_cannot_be_supplied(field):
    with pytest.raises(ValidationError):
        EquipmentCreate.model_validate({**MINIMAL, field: "unexpected"})


@pytest.mark.parametrize("specs", [None, {"gain": 10}, {"cfa_pattern": "unknown"}, {"cfa_pattern": None}])
def test_create_rejects_invalid_specifications(specs):
    with pytest.raises(ValidationError):
        EquipmentCreate(**MINIMAL, specifications=specs)


def test_patch_preserves_omission_clear_and_type_correction():
    change = EquipmentPatch(expected_version=1, notes="  ", equipment_type="filter")
    assert change.model_fields_set == {"expected_version", "notes", "equipment_type"}
    assert change.name is MISSING and change.notes is None
    assert change.model_dump() == {"expected_version": 1, "notes": None, "equipment_type": "filter"}
    assert EquipmentPatch(expected_version=1, notes=None).notes is None
    clear = EquipmentPatch(expected_version=1, specifications={"cfa_pattern": None})
    assert clear.model_dump()["specifications"] == {"cfa_pattern": None}
    assert EquipmentPatch(expected_version=1, name="Main", specifications={}).name == "Main"


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"name": None},
        {"status": None},
        {"specifications": None},
        {"specifications": {}},
        {"specifications": {"gain": 1}},
        {"id": SUMMARY["id"]},
    ],
)
def test_patch_requires_a_business_field(fields):
    with pytest.raises(ValidationError):
        EquipmentPatch(expected_version=1, **fields)


def test_summary_omits_private_and_detail_fields():
    assert (
        EquipmentSummary.model_validate({**SUMMARY, "name_key": "main", "notes": "private", "first_used_at_utc": None}).model_dump()
        == SUMMARY
    )
    with pytest.raises(ValidationError):
        EquipmentDetail.model_validate(SUMMARY)
