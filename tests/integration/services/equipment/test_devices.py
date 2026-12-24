"""Verify device profile persistence, revisions, types, and status changes."""

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPatch


@pytest.mark.parametrize(
    "requested_equipment_type",
    ["camera", "primary_optics", "optical_accessory", "filter", "other"],
)
def test_create_minimal_device_returns_committed_defaults(
    equipment_profile_service,
    committed_change_scopes,
    requested_equipment_type,
):
    """Create each equipment kind with active defaults and one change event."""
    committed_write_receipt = equipment_profile_service.create_equipment_profile(
        EquipmentCreate(equipment_type=requested_equipment_type, name="Phone", product_name="Mobile")
    )
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    affected_profile_record = committed_write_receipt.confirmed_write_result
    assert type(affected_profile_record.id) is int and affected_profile_record.id > 0
    assert committed_write_receipt.write_lookup_reference == {"resource_id": affected_profile_record.id}
    assert (affected_profile_record.status, affected_profile_record.row_version, affected_profile_record.equipment_type) == (
        "active",
        1,
        requested_equipment_type,
    )
    assert affected_profile_record.created_at_utc == affected_profile_record.updated_at_utc
    assert affected_profile_record.type_change_allowed and not affected_profile_record.has_capture_references
    assert affected_profile_record.specifications.model_dump() == {} and affected_profile_record.usage_summary == []
    assert equipment_profile_service.get_equipment_profile(affected_profile_record.id) == affected_profile_record
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_inactive_name_stays_reserved_across_types_and_rename_rolls_back(
    equipment_profile_service, primary_camera_profile, committed_change_scopes
):
    """Keep inactive names reserved and roll back conflicting renames."""
    other_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentCreate(name="Straße", product_name=primary_camera_profile.product_name, equipment_type="camera")
    ).confirmed_write_result
    assert other_equipment_profile.id != primary_camera_profile.id
    equipment_profile_service.update_equipment_profile(other_equipment_profile.id, EquipmentPatch(expected_version=1, status="inactive"))
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as create_operation_error:
        equipment_profile_service.create_equipment_profile(
            EquipmentCreate(name="  STRASSE ", product_name="Other", equipment_type="filter")
        )
    with pytest.raises(AstroPhotoError) as rename_operation_error:
        equipment_profile_service.update_equipment_profile(
            primary_camera_profile.id, EquipmentPatch(expected_version=1, name="strasse", notes="must roll back")
        )
    for raised_operation_error in (create_operation_error, rename_operation_error):
        assert raised_operation_error.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert raised_operation_error.value.details == {"reason": "name_taken"}
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id) == primary_camera_profile
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(status="all")).total == 2
    assert not committed_change_scopes


def test_display_case_and_multiple_fields_each_commit_once(equipment_profile_service, primary_camera_profile, committed_change_scopes):
    """Preserve display casing across multi-field updates and commit once."""
    case_updated_receipt = equipment_profile_service.update_equipment_profile(
        primary_camera_profile.id, EquipmentPatch(expected_version=1, name="MAIN")
    )
    assert case_updated_receipt.confirmed_write_result.name == "MAIN" and case_updated_receipt.confirmed_write_result.row_version == 2
    updated_operation_receipt = equipment_profile_service.update_equipment_profile(
        primary_camera_profile.id, EquipmentPatch(expected_version=2, name="New", product_name="Model", notes="Site", specifications={})
    )
    assert updated_operation_receipt.write_lookup_reference == {"resource_id": primary_camera_profile.id}
    assert updated_operation_receipt.confirmed_write_result == equipment_profile_service.get_equipment_profile(primary_camera_profile.id)
    assert (
        updated_operation_receipt.confirmed_write_result.row_version == 3
        and updated_operation_receipt.confirmed_write_result.created_at_utc == primary_camera_profile.created_at_utc
    )
    assert (
        updated_operation_receipt.confirmed_write_result.specifications == primary_camera_profile.specifications
        and updated_operation_receipt.confirmed_write_result.notes == "Site"
    )
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(q="main")).total == 0
    assert equipment_profile_service.list_equipment_profiles(EquipmentListInput(q="new")).total == 1
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT] * 2


def test_equal_update_skips_commit_and_rejects_stale_retry(equipment_profile_service, primary_camera_profile, committed_change_scopes):
    """Return equal details for a no-op and reject a stale equal request."""
    validated_patch_input = EquipmentPatch(
        expected_version=1, name=" Main ", notes=None, status="active", specifications={"cfa_pattern": "Mono"}
    )
    assert equipment_profile_service.update_equipment_profile(primary_camera_profile.id, validated_patch_input) == primary_camera_profile
    assert (
        equipment_profile_service.get_equipment_profile(primary_camera_profile.id) == primary_camera_profile and not committed_change_scopes
    )
    saved_operation_state = equipment_profile_service.update_equipment_profile(
        primary_camera_profile.id, EquipmentPatch(expected_version=1, notes="Site")
    ).confirmed_write_result
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_profile_service.update_equipment_profile(primary_camera_profile.id, EquipmentPatch(expected_version=1, notes="Site"))
    assert raised_equipment_error.value.code is ApplicationErrorCode.REVISION_CONFLICT
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id) == saved_operation_state
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_specifications_survive_new_sessions_and_clear_independently(equipment_profile_service, primary_camera_profile):
    """Persist specifications independently from notes across sessions."""
    equipment_profile_service.update_equipment_profile(
        primary_camera_profile.id, EquipmentPatch(expected_version=1, notes="Site", specifications={"cfa_pattern": "RGGB"})
    )
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id).specifications.cfa_pattern == "RGGB"
    equipment_profile_service.update_equipment_profile(primary_camera_profile.id, EquipmentPatch(expected_version=2, notes=None))
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id).notes is None
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id).specifications.cfa_pattern == "RGGB"
    equipment_profile_service.update_equipment_profile(
        primary_camera_profile.id, EquipmentPatch(expected_version=3, specifications={"cfa_pattern": None})
    )
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id).specifications.model_dump() == {}


@pytest.mark.parametrize("is_inactive_variant", [False, True])
def test_type_correction_preserves_identity_and_removes_old_specifications(
    equipment_profile_service, primary_camera_profile, is_inactive_variant
):
    """Correct equipment type in place, clearing incompatible specifications."""
    if is_inactive_variant:
        primary_camera_profile = equipment_profile_service.update_equipment_profile(
            primary_camera_profile.id, EquipmentPatch(expected_version=1, status="inactive")
        ).confirmed_write_result
    changed_profile_detail = equipment_profile_service.update_equipment_profile(
        primary_camera_profile.id, EquipmentPatch(expected_version=primary_camera_profile.row_version, equipment_type="filter")
    ).confirmed_write_result
    assert (
        changed_profile_detail.id == primary_camera_profile.id
        and changed_profile_detail.created_at_utc == primary_camera_profile.created_at_utc
    )
    assert (
        changed_profile_detail.status == primary_camera_profile.status
        and changed_profile_detail.row_version == primary_camera_profile.row_version + 1
    )
    assert changed_profile_detail.specifications.model_dump() == {}
    assert (
        equipment_profile_service.list_equipment_profiles(EquipmentListInput(type="filter", status="all")).items[0].id
        == changed_profile_detail.id
    )
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_profile_service.update_equipment_profile(
            primary_camera_profile.id,
            EquipmentPatch(expected_version=changed_profile_detail.row_version, name="Rejected", specifications={"cfa_pattern": "Mono"}),
        )
    assert raised_equipment_error.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id) == changed_profile_detail
    equipment_profile_service.update_equipment_profile(
        primary_camera_profile.id,
        EquipmentPatch(
            expected_version=changed_profile_detail.row_version, equipment_type="camera", specifications={"cfa_pattern": "BGGR"}
        ),
    )
    assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id).specifications.cfa_pattern == "BGGR"


@pytest.mark.parametrize("history_protection_case", ["active", "inactive", "history"])
def test_correction_is_locked_but_same_type_can_be_edited(
    equipment_profile_service,
    primary_camera_profile,
    history_protection_case,
    create_attached_setup,
    mark_profile_used,
    committed_change_scopes,
):
    """Lock type correction for references or history while allowing edits."""
    if history_protection_case == "history":
        mark_profile_used(primary_camera_profile.id)
    else:
        create_attached_setup(
            primary_camera_profile.id,
            requested_profile_status=history_protection_case,
        )
    before_operation_state = equipment_profile_service.get_equipment_profile(primary_camera_profile.id)
    assert not before_operation_state.type_change_allowed
    with pytest.raises(AstroPhotoError) as raised_equipment_error:
        equipment_profile_service.update_equipment_profile(
            primary_camera_profile.id, EquipmentPatch(expected_version=1, equipment_type="other", name="Rejected")
        )
    assert raised_equipment_error.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT and raised_equipment_error.value.details == {
        "reason": "type_locked"
    }
    assert (
        equipment_profile_service.get_equipment_profile(primary_camera_profile.id) == before_operation_state and not committed_change_scopes
    )
    saved_operation_state = equipment_profile_service.update_equipment_profile(
        primary_camera_profile.id, EquipmentPatch(expected_version=1, equipment_type="camera", name="Edited")
    )
    assert (
        saved_operation_state.confirmed_write_result.name == "Edited"
        and not saved_operation_state.confirmed_write_result.type_change_allowed
    )
    assert saved_operation_state.confirmed_write_result.usage_summary == before_operation_state.usage_summary


def test_status_changes_keep_inactive_setup_and_membership(
    equipment_setup_service, equipment_profile_service, primary_camera_profile, create_attached_setup, committed_change_scopes
):
    """Expose member status changes without revising an attached setup."""
    attached_setup_id = create_attached_setup(primary_camera_profile.id, requested_profile_status="inactive")
    before_operation_state = equipment_setup_service.get_setup_profile(attached_setup_id)
    for expected_row_version, requested_profile_status in enumerate(("inactive", "active"), 1):
        changed_profile_detail = equipment_profile_service.update_equipment_profile(
            primary_camera_profile.id, EquipmentPatch(expected_version=expected_row_version, status=requested_profile_status)
        ).confirmed_write_result
        assert changed_profile_detail.status == requested_profile_status and changed_profile_detail.row_version == expected_row_version + 1
        assert equipment_profile_service.get_equipment_profile(primary_camera_profile.id) == changed_profile_detail
        created_setup_profile = equipment_setup_service.get_setup_profile(attached_setup_id)
        assert (created_setup_profile.status, created_setup_profile.row_version) == ("inactive", before_operation_state.row_version)
        assert created_setup_profile.components[0].equipment.status == requested_profile_status
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT] * 2
