import pytest
from pydantic import MISSING

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import EquipmentProfileRecord
from astrophoto.database.repositories.equipment.setups import EquipmentSetupMemberRecord
from astrophoto.schemas.equipment import EquipmentSpecificationsPatch
from astrophoto.schemas.equipment_setup import SetupCreate, SetupPatch
from astrophoto.services.equipment.rules import (
    calculate_availability,
    changed_roles,
    current_members,
    merge_members,
    requires_save_as,
    resolve_specifications,
    validate_members,
)

C, P, A, B, F, X = range(1, 7)


@pytest.mark.parametrize(
    ("target", "patch", "expected"),
    [
        ("camera", MISSING, {"cfa_pattern": "Mono"}),
        ("camera", EquipmentSpecificationsPatch(), {"cfa_pattern": "Mono"}),
        ("camera", EquipmentSpecificationsPatch(cfa_pattern=None), {}),
        ("camera", EquipmentSpecificationsPatch(cfa_pattern="RGGB"), {"cfa_pattern": "RGGB"}),
        ("filter", MISSING, {}),
    ],
)
def test_resolve_specs_keeps_original_json_unchanged(target, patch, expected):
    original = {"cfa_pattern": "Mono"}
    assert resolve_specifications("camera", target, original, patch) == expected
    assert original == {"cfa_pattern": "Mono"}


@pytest.mark.parametrize("current", ["filter", "camera"])
@pytest.mark.parametrize("patch", [EquipmentSpecificationsPatch(), EquipmentSpecificationsPatch(cfa_pattern="Mono")])
def test_non_camera_target_requires_omitted_specifications(current, patch):
    with pytest.raises(AstroPhotoError) as caught:
        resolve_specifications(current, "filter", {}, patch)
    assert caught.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert caught.value.details == {"fields": {"specifications": "invalid_value"}}


def test_camera_only_and_merge_keep_unspecified_roles():
    original = merge_members(SetupCreate(name="Main", camera_id=C))
    camera = EquipmentProfileRecord(equipment_profile_equipment_type="camera", equipment_profile_status="active")
    validate_members(original, {C: camera})
    added = merge_members(SetupPatch(expected_version=1, primary_optics_id=P, filter_ids=[F]), original)
    assert changed_roles(original, added) == {"primary_optics": (P,), "filter": (F,)}
    cleared = merge_members(SetupPatch(expected_version=2, primary_optics_id=None, filter_ids=[]), added)
    assert cleared == original
    assert changed_roles(added, cleared) == {"primary_optics": (), "filter": ()}
    assert changed_roles(added, merge_members(SetupPatch(expected_version=2, notes="test"), added)) == {}


@pytest.mark.parametrize(
    ("fields", "field", "reason"),
    [
        ({"camera": ()}, "camera_id", "invalid_value"),
        ({"camera": (C, C)}, "camera_id", "duplicate"),
        ({"primary_optics": (P, P)}, "primary_optics_id", "duplicate"),
        ({"filter": (F, F)}, "filter_ids", "duplicate"),
        ({"other": (C,)}, "other_ids", "duplicate"),
        ({"filter": (X,)}, "filter_ids", "missing_equipment"),
        ({"primary_optics": (F,)}, "primary_optics_id", "invalid_value"),
    ],
)
def test_invalid_complete_target_reports_only_public_field_and_reason(fields, field, reason):
    devices = {
        C: EquipmentProfileRecord(equipment_profile_equipment_type="camera", equipment_profile_status="active"),
        F: EquipmentProfileRecord(equipment_profile_equipment_type="filter", equipment_profile_status="active"),
        P: EquipmentProfileRecord(equipment_profile_equipment_type="primary_optics", equipment_profile_status="active"),
    }
    with pytest.raises(AstroPhotoError) as caught:
        validate_members({"camera": (C,), **fields}, devices)
    assert caught.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert caught.value.details == {"fields": {field: reason}}


def test_inactive_member_can_be_retained_or_removed_but_not_added_replaced_or_copied():
    devices = {
        C: EquipmentProfileRecord(equipment_profile_equipment_type="camera", equipment_profile_status="active"),
        A: EquipmentProfileRecord(equipment_profile_equipment_type="filter", equipment_profile_status="inactive"),
        B: EquipmentProfileRecord(equipment_profile_equipment_type="filter", equipment_profile_status="inactive"),
    }
    original = {"camera": (C,), "filter": (A,)}
    validate_members(original, devices, previous=original)
    validate_members({"camera": (C,)}, devices, previous=original)
    for previous in (None, {"camera": (C,)}, {"camera": (C,), "filter": (B,)}):
        with pytest.raises(AstroPhotoError) as caught:
            validate_members(original, devices, previous=previous)
        assert caught.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert caught.value.details == {"reason": "inactive_member"}


def test_reordering_existing_accessories_keeps_membership_but_changes_the_optical_path():
    devices = {
        C: EquipmentProfileRecord(equipment_profile_equipment_type="camera", equipment_profile_status="active"),
        A: EquipmentProfileRecord(equipment_profile_equipment_type="optical_accessory", equipment_profile_status="inactive"),
        B: EquipmentProfileRecord(equipment_profile_equipment_type="optical_accessory", equipment_profile_status="active"),
    }
    original = {"camera": (C,), "optical_accessory": (A, B)}
    target = merge_members(SetupPatch(expected_version=1, optical_accessory_ids=[B, A]), original)
    validate_members(target, devices, previous=original)
    changes = changed_roles(original, target)
    assert changes == {"optical_accessory": (B, A)}
    assert requires_save_as(changes, has_history=True)


def test_order_is_significant_only_for_accessories_and_history_protects_core_roles():
    for role in ("filter", "other", "optical_accessory"):
        changes = changed_roles({role: (A, B)}, {role: (B, A)})
        assert bool(changes) == (role == "optical_accessory")
        assert requires_save_as(changes, has_history=True) == (role == "optical_accessory")
    for role in ("camera", "primary_optics", "optical_accessory", "filter", "other"):
        changes = changed_roles({role: (A,)}, {role: (B,)})
        assert changes == {role: (B,)}
        assert requires_save_as(changes, has_history=True) == (role not in ("filter", "other"))
        assert not requires_save_as(changes, has_history=False)


def test_all_reasons_follow_repository_order_and_warnings_do_not_block():
    members = [
        EquipmentSetupMemberRecord(role, position, key, role, "Name", "Model", "inactive", 1)
        for role, position, key in [
            ("camera", 0, C),
            ("primary_optics", 0, P),
            ("optical_accessory", 0, B),
            ("optical_accessory", 1, A),
            ("filter", 0, F),
            ("other", 0, X),
        ]
    ]
    original = current_members(members)
    assert original["optical_accessory"] == (B, A)
    availability = calculate_availability("inactive", members)
    assert not availability.available
    assert [row.equipment_id for row in availability.blockers] == [None, C, P, B, A]
    assert [row.code for row in availability.warnings] == ["filter_inactive", "other_inactive"]
    assert not calculate_availability("active", members).available
    assert calculate_availability("active", members[-2:]).available
    assert not calculate_availability("inactive", []).available
