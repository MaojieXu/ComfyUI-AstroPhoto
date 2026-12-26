"""Verify equipment type, specifications, and setup membership decisions."""

import pytest
from pydantic import MISSING

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import EquipmentProfileRecord
from astrophoto.database.repositories.equipment.setups import EquipmentSetupMemberRecord
from astrophoto.schemas.equipment import EquipmentSpecificationsPatch
from astrophoto.schemas.equipment_setup import EquipmentSetupCreateInput, EquipmentSetupPatchInput
from astrophoto.services.equipment.rules import (
    calculate_setup_availability,
    collect_changed_roles,
    group_current_members,
    merge_setup_members,
    resolve_equipment_specifications,
    should_create_setup_copy,
    validate_setup_members,
)

CAMERA_PROFILE_ID = 1
OPTICS_PROFILE_ID = 2
ACCESSORY_PROFILE_ID = 3
ALTERNATE_ACCESSORY_ID = 4
FILTER_PROFILE_ID = 5
OTHER_PROFILE_ID = 6


@pytest.mark.parametrize(
    (
        "target_equipment_type",
        "equipment_specification_patch",
        "expected_equipment_specifications",
    ),
    [
        ("camera", MISSING, {"cfa_pattern": "Mono"}),
        ("camera", EquipmentSpecificationsPatch(), {"cfa_pattern": "Mono"}),
        ("camera", EquipmentSpecificationsPatch(cfa_pattern=None), {}),
        ("camera", EquipmentSpecificationsPatch(cfa_pattern="RGGB"), {"cfa_pattern": "RGGB"}),
        ("filter", MISSING, {}),
    ],
)
def test_resolve_specifications_keeps_original_mapping_unchanged(
    target_equipment_type,
    equipment_specification_patch,
    expected_equipment_specifications,
):
    """Resolve specifications without mutating the stored source mapping."""
    original_equipment_specifications = {"cfa_pattern": "Mono"}
    assert (
        resolve_equipment_specifications(
            "camera",
            target_equipment_type,
            original_equipment_specifications,
            equipment_specification_patch,
        )
        == expected_equipment_specifications
    )
    assert original_equipment_specifications == {"cfa_pattern": "Mono"}


@pytest.mark.parametrize("current_equipment_type", ["filter", "camera"])
@pytest.mark.parametrize(
    "equipment_specification_patch",
    [
        EquipmentSpecificationsPatch(),
        EquipmentSpecificationsPatch(cfa_pattern="Mono"),
    ],
)
def test_non_camera_target_requires_omitted_specifications(current_equipment_type, equipment_specification_patch):
    """Reject explicit specifications when the target is not a camera."""
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        resolve_equipment_specifications(
            current_equipment_type,
            "filter",
            {},
            equipment_specification_patch,
        )
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert raised_equipment_error.value.public_error_details == {"fields": {"specifications": "invalid_value"}}


def test_camera_only_and_merge_keep_unspecified_roles():
    """Merge partial targets while keeping omitted member roles unchanged."""
    original_member_map = merge_setup_members(EquipmentSetupCreateInput(name="Main", camera_id=CAMERA_PROFILE_ID))
    camera_profile_record = EquipmentProfileRecord(
        equipment_profile_equipment_type="camera",
        equipment_profile_status="active",
    )
    validate_setup_members(original_member_map, {CAMERA_PROFILE_ID: camera_profile_record})
    added_member_map = merge_setup_members(
        EquipmentSetupPatchInput(
            expected_version=1,
            primary_optics_id=OPTICS_PROFILE_ID,
            filter_ids=[FILTER_PROFILE_ID],
        ),
        original_member_map,
    )
    assert collect_changed_roles(original_member_map, added_member_map) == {
        "primary_optics": (OPTICS_PROFILE_ID,),
        "filter": (FILTER_PROFILE_ID,),
    }
    cleared_member_map = merge_setup_members(
        EquipmentSetupPatchInput(
            expected_version=2,
            primary_optics_id=None,
            filter_ids=[],
        ),
        added_member_map,
    )
    assert cleared_member_map == original_member_map
    assert collect_changed_roles(added_member_map, cleared_member_map) == {
        "primary_optics": (),
        "filter": (),
    }
    assert (
        collect_changed_roles(
            added_member_map,
            merge_setup_members(
                EquipmentSetupPatchInput(expected_version=2, notes="test"),
                added_member_map,
            ),
        )
        == {}
    )


@pytest.mark.parametrize(
    (
        "invalid_member_fields",
        "validation_field_name",
        "expected_reason_code",
    ),
    [
        ({"camera": ()}, "camera_id", "invalid_value"),
        ({"camera": (CAMERA_PROFILE_ID, CAMERA_PROFILE_ID)}, "camera_id", "duplicate"),
        (
            {"primary_optics": (OPTICS_PROFILE_ID, OPTICS_PROFILE_ID)},
            "primary_optics_id",
            "duplicate",
        ),
        (
            {"filter": (FILTER_PROFILE_ID, FILTER_PROFILE_ID)},
            "filter_ids",
            "duplicate",
        ),
        ({"other": (CAMERA_PROFILE_ID,)}, "other_ids", "duplicate"),
        (
            {"filter": (OTHER_PROFILE_ID,)},
            "filter_ids",
            "missing_equipment",
        ),
        (
            {"primary_optics": (FILTER_PROFILE_ID,)},
            "primary_optics_id",
            "invalid_value",
        ),
    ],
)
def test_invalid_complete_target_reports_only_public_field_and_reason(
    invalid_member_fields,
    validation_field_name,
    expected_reason_code,
):
    """Report only the public member field and stable validation reason."""
    loaded_devices_by_id = {
        CAMERA_PROFILE_ID: EquipmentProfileRecord(
            equipment_profile_equipment_type="camera",
            equipment_profile_status="active",
        ),
        FILTER_PROFILE_ID: EquipmentProfileRecord(
            equipment_profile_equipment_type="filter",
            equipment_profile_status="active",
        ),
        OPTICS_PROFILE_ID: EquipmentProfileRecord(
            equipment_profile_equipment_type="primary_optics",
            equipment_profile_status="active",
        ),
    }
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        validate_setup_members(
            {"camera": (CAMERA_PROFILE_ID,), **invalid_member_fields},
            loaded_devices_by_id,
        )
    assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert raised_equipment_error.value.public_error_details == {"fields": {validation_field_name: expected_reason_code}}


def test_inactive_member_can_be_retained_or_removed_but_not_added_replaced_or_copied():
    """Allow retained inactive members while rejecting new inactive ones."""
    inactive_filter_id = 3
    alternate_inactive_filter_id = 4
    loaded_devices_by_id = {
        CAMERA_PROFILE_ID: EquipmentProfileRecord(
            equipment_profile_equipment_type="camera",
            equipment_profile_status="active",
        ),
        inactive_filter_id: EquipmentProfileRecord(
            equipment_profile_equipment_type="filter",
            equipment_profile_status="inactive",
        ),
        alternate_inactive_filter_id: EquipmentProfileRecord(
            equipment_profile_equipment_type="filter",
            equipment_profile_status="inactive",
        ),
    }
    original_member_map = {
        "camera": (CAMERA_PROFILE_ID,),
        "filter": (inactive_filter_id,),
    }
    validate_setup_members(
        original_member_map,
        loaded_devices_by_id,
        previous_members_by_role=original_member_map,
    )
    validate_setup_members(
        {"camera": (CAMERA_PROFILE_ID,)},
        loaded_devices_by_id,
        previous_members_by_role=original_member_map,
    )
    for previous_members_by_role in (
        None,
        {"camera": (CAMERA_PROFILE_ID,)},
        {
            "camera": (CAMERA_PROFILE_ID,),
            "filter": (alternate_inactive_filter_id,),
        },
    ):
        with pytest.raises(AstroPhotoError) as raised_equipment_error:
            validate_setup_members(
                original_member_map,
                loaded_devices_by_id,
                previous_members_by_role=previous_members_by_role,
            )
        assert raised_equipment_error.value.application_error_code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert raised_equipment_error.value.public_error_details == {"reason": "inactive_member"}


def test_reordering_existing_accessories_keeps_membership_but_changes_the_optical_path():
    """Treat accessory order as an optical-path change requiring a new copy."""
    loaded_devices_by_id = {
        CAMERA_PROFILE_ID: EquipmentProfileRecord(
            equipment_profile_equipment_type="camera",
            equipment_profile_status="active",
        ),
        ACCESSORY_PROFILE_ID: EquipmentProfileRecord(
            equipment_profile_equipment_type="optical_accessory",
            equipment_profile_status="inactive",
        ),
        ALTERNATE_ACCESSORY_ID: EquipmentProfileRecord(
            equipment_profile_equipment_type="optical_accessory",
            equipment_profile_status="active",
        ),
    }
    original_member_map = {
        "camera": (CAMERA_PROFILE_ID,),
        "optical_accessory": (ACCESSORY_PROFILE_ID, ALTERNATE_ACCESSORY_ID),
    }
    target_member_map = merge_setup_members(
        EquipmentSetupPatchInput(
            expected_version=1,
            optical_accessory_ids=[
                ALTERNATE_ACCESSORY_ID,
                ACCESSORY_PROFILE_ID,
            ],
        ),
        original_member_map,
    )
    validate_setup_members(
        target_member_map,
        loaded_devices_by_id,
        previous_members_by_role=original_member_map,
    )
    changed_member_roles = collect_changed_roles(original_member_map, target_member_map)
    assert changed_member_roles == {
        "optical_accessory": (
            ALTERNATE_ACCESSORY_ID,
            ACCESSORY_PROFILE_ID,
        )
    }
    assert should_create_setup_copy(changed_member_roles, has_capture_history=True)


def test_order_is_significant_only_for_accessories_and_history_protects_core_roles():
    """Apply order sensitivity and history protection to the exact roles."""
    first_member_id = 3
    second_member_id = 4
    for member_equipment_role in ("filter", "other", "optical_accessory"):
        changed_member_roles = collect_changed_roles(
            {
                member_equipment_role: (
                    first_member_id,
                    second_member_id,
                )
            },
            {
                member_equipment_role: (
                    second_member_id,
                    first_member_id,
                )
            },
        )
        assert bool(changed_member_roles) == (member_equipment_role == "optical_accessory")
        assert should_create_setup_copy(changed_member_roles, has_capture_history=True) == (member_equipment_role == "optical_accessory")
    for member_equipment_role in (
        "camera",
        "primary_optics",
        "optical_accessory",
        "filter",
        "other",
    ):
        changed_member_roles = collect_changed_roles(
            {member_equipment_role: (first_member_id,)},
            {member_equipment_role: (second_member_id,)},
        )
        assert changed_member_roles == {member_equipment_role: (second_member_id,)}
        assert should_create_setup_copy(changed_member_roles, has_capture_history=True) == (
            member_equipment_role not in ("filter", "other")
        )
        assert not should_create_setup_copy(changed_member_roles, has_capture_history=False)


def test_all_reasons_follow_repository_order_and_warnings_do_not_block():
    """Preserve repository order in blockers and warnings without false blocks."""
    ordered_member_rows = [
        EquipmentSetupMemberRecord(
            member_equipment_role,
            member_position_index,
            member_resource_id,
            member_equipment_role,
            "Name",
            "Model",
            "inactive",
            1,
        )
        for (
            member_equipment_role,
            member_position_index,
            member_resource_id,
        ) in [
            ("camera", 0, CAMERA_PROFILE_ID),
            ("primary_optics", 0, OPTICS_PROFILE_ID),
            ("optical_accessory", 0, ALTERNATE_ACCESSORY_ID),
            ("optical_accessory", 1, ACCESSORY_PROFILE_ID),
            ("filter", 0, FILTER_PROFILE_ID),
            ("other", 0, OTHER_PROFILE_ID),
        ]
    ]
    original_member_map = group_current_members(ordered_member_rows)
    assert original_member_map["optical_accessory"] == (
        ALTERNATE_ACCESSORY_ID,
        ACCESSORY_PROFILE_ID,
    )
    computed_setup_availability = calculate_setup_availability("inactive", ordered_member_rows)
    assert not computed_setup_availability.is_setup_available
    assert [blocker_issue_record.blocking_equipment_identifier for blocker_issue_record in computed_setup_availability.equipment_setup_blockers] == [
        None,
        CAMERA_PROFILE_ID,
        OPTICS_PROFILE_ID,
        ALTERNATE_ACCESSORY_ID,
        ACCESSORY_PROFILE_ID,
    ]
    assert [warning_issue_record.warning_reason_code for warning_issue_record in computed_setup_availability.equipment_setup_warnings] == [
        "filter_inactive",
        "other_inactive",
    ]
    assert not calculate_setup_availability("active", ordered_member_rows).is_setup_available
    assert calculate_setup_availability("active", ordered_member_rows[-2:]).is_setup_available
    assert not calculate_setup_availability("inactive", []).is_setup_available
