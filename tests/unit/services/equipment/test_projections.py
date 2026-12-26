"""Verify detached equipment and setup projections."""

from dataclasses import replace

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
from astrophoto.database.repositories.equipment.references import SetupReferenceRecord
from astrophoto.database.repositories.equipment.setups import EquipmentSetupMemberRecord
from astrophoto.services.equipment.projections import (
    project_equipment_detail,
    project_setup_detail,
    project_setup_summary,
)

CAMERA_PROFILE_ID = 1
SETUP_PROFILE_ID = 2
PROFILE_TIMESTAMP_UTC = "2026-12-18T09:00:00.000000Z"
PROFILE_RECORD_DEFAULTS = dict(
    equipment_profile_status="active",
    profile_row_version=2,
    created_at_utc=PROFILE_TIMESTAMP_UTC,
    updated_at_utc=PROFILE_TIMESTAMP_UTC,
    equipment_profile_notes=None,
)
CAMERA_MEMBER_ROW = EquipmentSetupMemberRecord("camera", 0, CAMERA_PROFILE_ID, "camera", "Main", "ASI2600", "active", 3)
PRIMARY_OPTICS_MEMBER_ROW = EquipmentSetupMemberRecord("primary_optics", 0, 3, "primary_optics", "Wide", "APO", "active", 1)


@pytest.mark.parametrize(
    ("has_capture_history", "has_setup_reference"),
    [(False, False), (True, False), (False, True), (True, True)],
)
def test_current_setup_references_are_independent_of_capture_history(has_capture_history, has_setup_reference):
    """Keep current setup references separate from historical capture state."""
    camera_profile_record = EquipmentProfileRecord(
        **PROFILE_RECORD_DEFAULTS,
        equipment_profile_id=CAMERA_PROFILE_ID,
        equipment_profile_name="Main",
        equipment_name_key="main",
        equipment_profile_equipment_type="camera",
        equipment_profile_product_name="ASI2600",
        equipment_profile_specifications={"cfa_pattern": "Mono"},
        first_used_at_utc=PROFILE_TIMESTAMP_UTC if has_capture_history else None,
    )
    setup_reference_records = [SetupReferenceRecord(SETUP_PROFILE_ID, "Night")] if has_setup_reference else []
    equipment_detail_result = project_equipment_detail(camera_profile_record, setup_reference_records)
    assert equipment_detail_result.is_equipment_type_change_allowed == (not has_capture_history and not has_setup_reference)
    assert equipment_detail_result.has_capture_references == has_capture_history
    assert [
        usage_summary_item.equipment_profile_identifier for usage_summary_item in equipment_detail_result.equipment_usage_references
    ] == ([SETUP_PROFILE_ID] if has_setup_reference else [])
    assert equipment_detail_result.equipment_specifications_record.color_filter_array_pattern == "Mono"
    private_profile_fields = {"equipment_name_key", "name_key", "first_used_at_utc"}
    assert private_profile_fields.isdisjoint(equipment_detail_result.model_dump())
    assert private_profile_fields.isdisjoint(equipment_detail_result.model_dump(by_alias=True))


def test_details_keep_member_identity_and_current_status_without_changing_parent():
    """Preserve member identity and current status without mutating parent state."""
    setup_profile_record = EquipmentSetupRecord(
        **PROFILE_RECORD_DEFAULTS,
        equipment_profile_id=SETUP_PROFILE_ID,
        equipment_profile_name="Night",
        first_used_at_utc=PROFILE_TIMESTAMP_UTC,
    )
    assert project_setup_summary(setup_profile_record, [CAMERA_MEMBER_ROW]).setup_availability_report.is_setup_available
    setup_detail_result = project_setup_detail(
        setup_profile_record,
        [replace(CAMERA_MEMBER_ROW, member_profile_status="inactive")],
    )
    assert setup_detail_result.profile_status_kind == "active"
    assert setup_detail_result.profile_row_version == 2
    assert setup_detail_result.has_capture_references
    assert setup_detail_result.member_name_summary.camera_profile_name == "Main"
    assert setup_detail_result.member_name_summary.primary_optics_profile_name is None
    assert setup_detail_result.ordered_setup_components[0].equipment_profile_summary.equipment_profile_identifier == CAMERA_PROFILE_ID
    assert setup_detail_result.ordered_setup_components[0].equipment_profile_summary.profile_row_version == 3
    assert setup_detail_result.setup_availability_report.equipment_setup_blockers[0].blocker_reason_code == "camera_inactive"


@pytest.mark.parametrize(
    "invalid_member_rows",
    [
        [],
        [replace(CAMERA_MEMBER_ROW, member_position_index=1)],
        [replace(CAMERA_MEMBER_ROW, member_equipment_type="filter")],
        [CAMERA_MEMBER_ROW, replace(CAMERA_MEMBER_ROW, member_position_index=1, member_equipment_id=4, member_display_name="Backup")],
        [
            CAMERA_MEMBER_ROW,
            PRIMARY_OPTICS_MEMBER_ROW,
            replace(PRIMARY_OPTICS_MEMBER_ROW, member_position_index=1, member_equipment_id=5, member_display_name="Long"),
        ],
    ],
)
def test_invalid_stored_membership_cannot_be_advertised_as_available(
    invalid_member_rows,
):
    """Reject stored setups whose required member structure is inconsistent."""
    with pytest.raises(AstroPhotoError) as raised_projection_error:
        project_setup_summary(
            EquipmentSetupRecord(
                **PROFILE_RECORD_DEFAULTS,
                equipment_profile_id=SETUP_PROFILE_ID,
                equipment_profile_name="Night",
            ),
            invalid_member_rows,
        )
    assert raised_projection_error.value.application_error_code is ApplicationErrorCode.DATABASE_INVALID
