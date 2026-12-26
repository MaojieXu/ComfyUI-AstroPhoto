"""Validate equipment setup creation, patch, availability, and detail schemas."""

import pytest
from pydantic import MISSING, ValidationError

from astrophoto.schemas.equipment_setup import (
    EquipmentSetupAvailabilityRecord,
    EquipmentSetupComponentRecord,
    EquipmentSetupCreateInput,
    EquipmentSetupCreateSelectionInput,
    EquipmentSetupDetailRecord,
    EquipmentSetupPatchInput,
    EquipmentSetupPatchSelectionInput,
)

CAMERA_PROFILE_IDENTIFIER = 1
FIRST_ACCESSORY_IDENTIFIER = 2
SECOND_ACCESSORY_IDENTIFIER = 3
FILTER_PROFILE_IDENTIFIER = 3


@pytest.mark.parametrize(
    "setup_request_model, required_setup_fields",
    [
        (EquipmentSetupCreateSelectionInput, {"name": "Night", "camera_id": CAMERA_PROFILE_IDENTIFIER}),
        (EquipmentSetupPatchSelectionInput, {"expected_version": 1}),
    ],
)
def test_setup_selector_schema_matches_runtime_errors(setup_request_model, required_setup_fields):
    conflicting_member_selectors = (
        {"camera_id": CAMERA_PROFILE_IDENTIFIER, "camera": "Main"},
        {"primary_optics_id": None, "primary_optics": None},
        {"optical_accessory_ids": [], "optical_accessories": []},
        {"filter_ids": [], "filters": []},
        {"other_ids": [], "others": []},
    )
    assert setup_request_model.model_json_schema()["allOf"] == [
        {"not": {"required": list(member_selector_fields)}} for member_selector_fields in conflicting_member_selectors
    ]
    for member_selector_fields in conflicting_member_selectors:
        with pytest.raises(ValidationError) as selector_validation_error:
            setup_request_model.model_validate(required_setup_fields | member_selector_fields)
        selector_error_details = selector_validation_error.value.errors()[0]
        assert selector_error_details["type"] == "selector_exclusive"
        assert selector_error_details["ctx"]["related_fields"] == tuple(member_selector_fields)


def test_camera_only_setup_and_explicit_clears():
    created_setup_request = EquipmentSetupCreateInput(
        name="Night",
        camera_id=CAMERA_PROFILE_IDENTIFIER,
    )
    assert created_setup_request.primary_optics_profile_identifier is None
    assert created_setup_request.profile_notes_text is None
    assert (
        created_setup_request.optical_accessory_profile_identifiers
        == created_setup_request.filter_profile_identifiers
        == created_setup_request.other_profile_identifiers
        == []
    )
    validated_setup_patch = EquipmentSetupPatchInput(
        expected_version=2,
        filter_ids=[],
        primary_optics_id=None,
    )
    assert validated_setup_patch.camera_profile_identifier is MISSING
    assert validated_setup_patch.other_profile_identifiers is MISSING
    assert validated_setup_patch.model_dump(by_alias=True) == {
        "expected_version": 2,
        "filter_ids": [],
        "primary_optics_id": None,
    }


def test_member_order_and_duplicates_reach_the_service_unchanged():
    created_setup_request = EquipmentSetupCreateInput(
        name="Night",
        camera_id=CAMERA_PROFILE_IDENTIFIER,
        optical_accessory_ids=[
            SECOND_ACCESSORY_IDENTIFIER,
            FIRST_ACCESSORY_IDENTIFIER,
            SECOND_ACCESSORY_IDENTIFIER,
        ],
    )
    assert created_setup_request.optical_accessory_profile_identifiers == [
        SECOND_ACCESSORY_IDENTIFIER,
        FIRST_ACCESSORY_IDENTIFIER,
        SECOND_ACCESSORY_IDENTIFIER,
    ]


@pytest.mark.parametrize(
    "setup_field_payload",
    [
        {},
        {"camera_id": None},
        {"camera_id": str(CAMERA_PROFILE_IDENTIFIER)},
        {"camera_id": CAMERA_PROFILE_IDENTIFIER, "filter_ids": None},
        {"camera_id": CAMERA_PROFILE_IDENTIFIER, "status": "active"},
    ],
)
def test_create_requires_single_valid_camera(setup_field_payload):
    with pytest.raises(ValidationError):
        EquipmentSetupCreateInput(name="Night", **setup_field_payload)


@pytest.mark.parametrize(
    "invalid_setup_fields",
    [
        {},
        {"camera_id": None},
        {"camera_id": [CAMERA_PROFILE_IDENTIFIER]},
        {"other_ids": [None]},
        {"filter_ids": None},
        {"filter_ids": ["x"]},
        {"optical_accessory_ids": None},
    ],
)
def test_invalid_setup_patch(invalid_setup_fields):
    with pytest.raises(ValidationError):
        EquipmentSetupPatchInput(expected_version=1, **invalid_setup_fields)


def test_availability_separates_warnings_from_blockers():
    inactive_filter_warning_payload = {
        "code": "filter_inactive",
        "equipment_id": FILTER_PROFILE_IDENTIFIER,
    }
    inactive_setup_blocker_payload = {
        "code": "setup_inactive",
        "equipment_id": None,
    }
    inactive_camera_blocker_payload = {
        "code": "camera_inactive",
        "equipment_id": CAMERA_PROFILE_IDENTIFIER,
    }
    assert EquipmentSetupAvailabilityRecord(
        available=True,
        blockers=[],
        warnings=[inactive_filter_warning_payload],
    ).is_setup_available
    validated_unavailable_setup = EquipmentSetupAvailabilityRecord(
        available=False,
        blockers=[
            inactive_setup_blocker_payload,
            inactive_camera_blocker_payload,
        ],
        warnings=[inactive_filter_warning_payload],
    )
    assert [
        setup_blocker_record.blocking_equipment_identifier
        for setup_blocker_record in validated_unavailable_setup.equipment_setup_blockers
    ] == [None, CAMERA_PROFILE_IDENTIFIER]
    for invalid_blocker_payload in (
        inactive_filter_warning_payload,
        {**inactive_camera_blocker_payload, "equipment_id": None},
        {
            **inactive_setup_blocker_payload,
            "equipment_id": CAMERA_PROFILE_IDENTIFIER,
        },
    ):
        with pytest.raises(ValidationError):
            EquipmentSetupAvailabilityRecord(
                available=False,
                blockers=[invalid_blocker_payload],
                warnings=[],
            )
    with pytest.raises(ValidationError):
        EquipmentSetupAvailabilityRecord(
            available=True,
            blockers=[inactive_camera_blocker_payload],
            warnings=[],
        )
    with pytest.raises(ValidationError):
        EquipmentSetupAvailabilityRecord(
            available=True,
            blockers=[],
            warnings=[inactive_camera_blocker_payload],
        )


def test_detail_has_ordered_component_ids_and_no_internal_member_fields():
    profile_base_payload = {"status": "active", "row_version": 1}
    setup_component_payloads = [
        {
            "role": member_role_name,
            "position": member_position_index,
            "equipment": {
                **profile_base_payload,
                "id": member_equipment_identifier,
                "name": equipment_display_name,
                "equipment_type": member_role_name,
                "product_name": equipment_display_name,
                "name_key": equipment_display_name.lower(),
            },
        }
        for (
            member_role_name,
            member_position_index,
            member_equipment_identifier,
            equipment_display_name,
        ) in [
            ("camera", 0, CAMERA_PROFILE_IDENTIFIER, "Main"),
            ("optical_accessory", 0, SECOND_ACCESSORY_IDENTIFIER, "B"),
            ("optical_accessory", 1, FIRST_ACCESSORY_IDENTIFIER, "A"),
        ]
    ]
    created_timestamp_text = "2026-12-18T09:00:00.000000Z"
    validated_setup_detail = EquipmentSetupDetailRecord(
        **profile_base_payload,
        id=4,
        name="Night",
        notes=None,
        created_at_utc=created_timestamp_text,
        updated_at_utc=created_timestamp_text,
        has_capture_references=False,
        summary={"camera": "Main", "primary_optics": None, "accessories": ["B", "A"], "filters": [], "others": []},
        availability={"available": True, "blockers": [], "warnings": []},
        components=setup_component_payloads,
    )
    assert [
        setup_component_record.equipment_profile_summary.equipment_profile_identifier
        for setup_component_record in validated_setup_detail.ordered_setup_components
    ] == [
        CAMERA_PROFILE_IDENTIFIER,
        SECOND_ACCESSORY_IDENTIFIER,
        FIRST_ACCESSORY_IDENTIFIER,
    ]
    assert "name_key" not in validated_setup_detail.model_dump(by_alias=True)["components"][0]["equipment"]
    with pytest.raises(ValidationError):
        EquipmentSetupComponentRecord.model_validate({**setup_component_payloads[0], "position": -1})
