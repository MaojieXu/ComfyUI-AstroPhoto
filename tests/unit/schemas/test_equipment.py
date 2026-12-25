"""Validate equipment request schemas and public summary projections."""

import pytest
from pydantic import MISSING, ValidationError

from astrophoto.schemas.equipment import (
    EquipmentProfileCreateInput,
    EquipmentProfileDetailRecord,
    EquipmentProfilePatchInput,
    EquipmentProfileSummaryRecord,
)

MINIMAL_EQUIPMENT_PAYLOAD = {
    "equipment_type": "camera",
    "name": "Main",
    "product_name": "ASI2600",
}
SUMMARY_EQUIPMENT_PAYLOAD = {
    **MINIMAL_EQUIPMENT_PAYLOAD,
    "id": 1,
    "status": "active",
    "row_version": 1,
}


@pytest.mark.parametrize("invalid_profile_version", [1.5, True])
def test_equipment_patch_rejects_non_integer_versions(invalid_profile_version):
    with pytest.raises(ValidationError):
        EquipmentProfilePatchInput(expected_version=invalid_profile_version, notes="Changed")


@pytest.mark.parametrize(
    "declared_equipment_kind",
    ["camera", "filter", "optical_accessory", "primary_optics", "other"],
)
def test_minimal_profile_and_camera_only_specs(declared_equipment_kind):
    validated_equipment_fields = {
        **MINIMAL_EQUIPMENT_PAYLOAD,
        "equipment_type": declared_equipment_kind,
    }
    assert EquipmentProfileCreateInput.model_validate(validated_equipment_fields).camera_specifications_input is MISSING
    if declared_equipment_kind != "camera":
        for optional_specifications_payload in ({}, {"cfa_pattern": "Mono"}):
            with pytest.raises(ValidationError):
                EquipmentProfileCreateInput(
                    **validated_equipment_fields,
                    specifications=optional_specifications_payload,
                )


@pytest.mark.parametrize(
    "declared_cfa_pattern",
    ["Mono", "RGGB", "BGGR", "GRBG", "GBRG", "X-Trans", "other"],
)
def test_camera_patterns_preserve_cfa_value(declared_cfa_pattern):
    created_equipment_model = EquipmentProfileCreateInput(
        **MINIMAL_EQUIPMENT_PAYLOAD,
        specifications={"cfa_pattern": declared_cfa_pattern},
    )
    assert created_equipment_model.model_dump(by_alias=True)["specifications"] == {
        "cfa_pattern": declared_cfa_pattern
    }


@pytest.mark.parametrize(
    "unsupported_server_field_name",
    [
        "id",
        "status",
        "row_version",
        "name_key",
        "created_at_utc",
        "updated_at_utc",
        "first_used_at_utc",
        "has_capture_references",
    ],
)
def test_server_fields_cannot_be_supplied(unsupported_server_field_name):
    with pytest.raises(ValidationError):
        EquipmentProfileCreateInput.model_validate(
            {
                **MINIMAL_EQUIPMENT_PAYLOAD,
                unsupported_server_field_name: "unexpected",
            }
        )


@pytest.mark.parametrize(
    "invalid_specifications_payload",
    [None, {"gain": 10}, {"cfa_pattern": "unknown"}, {"cfa_pattern": None}],
)
def test_create_rejects_invalid_specifications(invalid_specifications_payload):
    with pytest.raises(ValidationError):
        EquipmentProfileCreateInput(
            **MINIMAL_EQUIPMENT_PAYLOAD,
            specifications=invalid_specifications_payload,
        )


def test_patch_preserves_omission_clear_and_type_correction():
    validated_patch_model = EquipmentProfilePatchInput(
        expected_version=1,
        notes="  ",
        equipment_type="filter",
    )
    assert validated_patch_model.model_fields_set == {
        "expected_profile_version",
        "profile_notes_text",
        "equipment_type_kind",
    }
    assert validated_patch_model.profile_display_name is MISSING and validated_patch_model.profile_notes_text is None
    assert validated_patch_model.model_dump(by_alias=True) == {
        "expected_version": 1,
        "notes": None,
        "equipment_type": "filter",
    }
    assert EquipmentProfilePatchInput(expected_version=1, notes=None).profile_notes_text is None
    explicit_null_patch_model = EquipmentProfilePatchInput(
        expected_version=1,
        specifications={"cfa_pattern": None},
    )
    assert explicit_null_patch_model.model_dump(by_alias=True)["specifications"] == {
        "cfa_pattern": None
    }
    assert EquipmentProfilePatchInput(expected_version=1, name="Main", specifications={}).profile_display_name == "Main"


@pytest.mark.parametrize(
    "patch_field_values",
    [
        {},
        {"name": None},
        {"status": None},
        {"specifications": None},
        {"specifications": {}},
        {"specifications": {"gain": 1}},
        {"id": SUMMARY_EQUIPMENT_PAYLOAD["id"]},
    ],
)
def test_patch_requires_explicit_business_field(patch_field_values):
    with pytest.raises(ValidationError):
        EquipmentProfilePatchInput(expected_version=1, **patch_field_values)


def test_summary_omits_private_and_detail_fields():
    assert (
        EquipmentProfileSummaryRecord.model_validate(
            {
                **SUMMARY_EQUIPMENT_PAYLOAD,
                "name_key": "main",
                "notes": "private",
                "first_used_at_utc": None,
            }
        ).model_dump(by_alias=True)
        == SUMMARY_EQUIPMENT_PAYLOAD
    )
    with pytest.raises(ValidationError):
        EquipmentProfileDetailRecord.model_validate(SUMMARY_EQUIPMENT_PAYLOAD)
