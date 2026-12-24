from dataclasses import replace

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
from astrophoto.database.repositories.equipment.references import SetupReferenceRecord
from astrophoto.database.repositories.equipment.setups import EquipmentSetupMemberRecord
from astrophoto.services.equipment.projections import equipment_detail, setup_detail, setup_summary

C = 1
S = 2
STAMP = "2026-12-18T09:00:00.000000Z"
PROFILE = dict(
    equipment_profile_status="active", profile_row_version=2, created_at_utc=STAMP, updated_at_utc=STAMP, equipment_profile_notes=None
)
CAMERA = EquipmentSetupMemberRecord("camera", 0, C, "camera", "Main", "ASI2600", "active", 3)


@pytest.mark.parametrize(("history", "referenced"), [(False, False), (True, False), (False, True), (True, True)])
def test_current_locations_are_independent_of_capture_history(history, referenced):
    camera = EquipmentProfileRecord(
        **PROFILE,
        equipment_profile_id=C,
        equipment_profile_name="Main",
        equipment_name_key="main",
        equipment_profile_equipment_type="camera",
        equipment_profile_product_name="ASI2600",
        equipment_profile_specifications={"cfa_pattern": "Mono"},
        first_used_at_utc=STAMP if history else None,
    )
    refs = [SetupReferenceRecord(S, "Night")] if referenced else []
    result = equipment_detail(camera, refs)
    assert result.type_change_allowed == (not history and not referenced)
    assert result.has_capture_references == history
    assert [item.id for item in result.usage_summary] == ([S] if referenced else [])
    assert result.specifications.cfa_pattern == "Mono"
    assert not {"name_key", "first_used_at_utc"}.intersection(result.model_dump())


def test_details_keep_member_identity_and_current_status_without_changing_parent():
    setup = EquipmentSetupRecord(**PROFILE, equipment_profile_id=S, equipment_profile_name="Night", first_used_at_utc=STAMP)
    assert setup_summary(setup, [CAMERA]).availability.available
    result = setup_detail(setup, [replace(CAMERA, member_profile_status="inactive")])
    assert result.status == "active" and result.row_version == 2
    assert result.has_capture_references
    assert result.summary.camera == "Main" and result.summary.primary_optics is None
    assert result.components[0].equipment.id == C
    assert result.components[0].equipment.row_version == 3
    assert result.availability.blockers[0].code == "camera_inactive"


@pytest.mark.parametrize("rows", [[], [replace(CAMERA, member_position_index=1)], [replace(CAMERA, member_equipment_type="filter")]])
def test_invalid_stored_membership_cannot_be_advertised_as_available(rows):
    with pytest.raises(AstroPhotoError) as caught:
        setup_summary(EquipmentSetupRecord(**PROFILE, equipment_profile_id=S, equipment_profile_name="Night"), rows)
    assert caught.value.code is ApplicationErrorCode.DATABASE_INVALID
