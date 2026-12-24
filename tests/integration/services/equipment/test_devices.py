import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPatch


@pytest.mark.parametrize("kind", ["camera", "primary_optics", "optical_accessory", "filter", "other"])
def test_create_minimal_device_returns_committed_defaults(devices, committed_change_scopes, kind):
    receipt = devices.create(EquipmentCreate(equipment_type=kind, name="Phone", product_name="Mobile"))
    assert isinstance(receipt, CommittedWriteReceipt)
    item = receipt.confirmed_write_result
    assert type(item.id) is int and item.id > 0
    assert receipt.write_lookup_reference == {"resource_id": item.id}
    assert (item.status, item.row_version, item.equipment_type) == ("active", 1, kind)
    assert item.created_at_utc == item.updated_at_utc
    assert item.type_change_allowed and not item.has_capture_references
    assert item.specifications.model_dump() == {} and item.usage_summary == []
    assert devices.get(item.id) == item
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_inactive_name_stays_reserved_across_types_and_rename_rolls_back(devices, camera, committed_change_scopes):
    other = devices.create(EquipmentCreate(name="Straße", product_name=camera.product_name, equipment_type="camera")).confirmed_write_result
    assert other.id != camera.id
    devices.update(other.id, EquipmentPatch(expected_version=1, status="inactive"))
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as creating:
        devices.create(EquipmentCreate(name="  STRASSE ", product_name="Other", equipment_type="filter"))
    with pytest.raises(AstroPhotoError) as renaming:
        devices.update(camera.id, EquipmentPatch(expected_version=1, name="strasse", notes="must roll back"))
    for error in (creating, renaming):
        assert error.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert error.value.details == {"reason": "name_taken"}
    assert devices.get(camera.id) == camera
    assert devices.list(EquipmentListInput(status="all")).total == 2
    assert not committed_change_scopes


def test_display_case_and_multiple_fields_each_commit_once(devices, camera, committed_change_scopes):
    case = devices.update(camera.id, EquipmentPatch(expected_version=1, name="MAIN"))
    assert case.confirmed_write_result.name == "MAIN" and case.confirmed_write_result.row_version == 2
    updated = devices.update(
        camera.id, EquipmentPatch(expected_version=2, name="New", product_name="Model", notes="Site", specifications={})
    )
    assert updated.write_lookup_reference == {"resource_id": camera.id}
    assert updated.confirmed_write_result == devices.get(camera.id)
    assert updated.confirmed_write_result.row_version == 3 and updated.confirmed_write_result.created_at_utc == camera.created_at_utc
    assert updated.confirmed_write_result.specifications == camera.specifications and updated.confirmed_write_result.notes == "Site"
    assert devices.list(EquipmentListInput(q="main")).total == 0
    assert devices.list(EquipmentListInput(q="new")).total == 1
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT] * 2


def test_equal_update_is_not_a_commit_and_stale_equal_update_is_rejected(devices, camera, committed_change_scopes):
    patch = EquipmentPatch(expected_version=1, name=" Main ", notes=None, status="active", specifications={"cfa_pattern": "Mono"})
    assert devices.update(camera.id, patch) == camera
    assert devices.get(camera.id) == camera and not committed_change_scopes
    saved = devices.update(camera.id, EquipmentPatch(expected_version=1, notes="Site")).confirmed_write_result
    with pytest.raises(AstroPhotoError) as caught:
        devices.update(camera.id, EquipmentPatch(expected_version=1, notes="Site"))
    assert caught.value.code is ApplicationErrorCode.REVISION_CONFLICT
    assert devices.get(camera.id) == saved
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_specifications_survive_new_sessions_and_clear_independently(devices, camera):
    devices.update(camera.id, EquipmentPatch(expected_version=1, notes="Site", specifications={"cfa_pattern": "RGGB"}))
    assert devices.get(camera.id).specifications.cfa_pattern == "RGGB"
    devices.update(camera.id, EquipmentPatch(expected_version=2, notes=None))
    assert devices.get(camera.id).notes is None
    assert devices.get(camera.id).specifications.cfa_pattern == "RGGB"
    devices.update(camera.id, EquipmentPatch(expected_version=3, specifications={"cfa_pattern": None}))
    assert devices.get(camera.id).specifications.model_dump() == {}


@pytest.mark.parametrize("inactive", [False, True])
def test_type_correction_preserves_identity_and_removes_old_specs(devices, camera, inactive):
    if inactive:
        camera = devices.update(camera.id, EquipmentPatch(expected_version=1, status="inactive")).confirmed_write_result
    changed = devices.update(camera.id, EquipmentPatch(expected_version=camera.row_version, equipment_type="filter")).confirmed_write_result
    assert changed.id == camera.id and changed.created_at_utc == camera.created_at_utc
    assert changed.status == camera.status and changed.row_version == camera.row_version + 1
    assert changed.specifications.model_dump() == {}
    assert devices.list(EquipmentListInput(type="filter", status="all")).items[0].id == changed.id
    with pytest.raises(AstroPhotoError) as caught:
        devices.update(
            camera.id, EquipmentPatch(expected_version=changed.row_version, name="Rejected", specifications={"cfa_pattern": "Mono"})
        )
    assert caught.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert devices.get(camera.id) == changed
    devices.update(
        camera.id, EquipmentPatch(expected_version=changed.row_version, equipment_type="camera", specifications={"cfa_pattern": "BGGR"})
    )
    assert devices.get(camera.id).specifications.cfa_pattern == "BGGR"


@pytest.mark.parametrize("protection", ["active", "inactive", "history"])
def test_correction_is_locked_but_same_type_can_be_edited(devices, camera, protection, attach_setup, mark_used, committed_change_scopes):
    if protection == "history":
        mark_used(camera.id)
    else:
        attach_setup(camera.id, status=protection)
    before = devices.get(camera.id)
    assert not before.type_change_allowed
    with pytest.raises(AstroPhotoError) as caught:
        devices.update(camera.id, EquipmentPatch(expected_version=1, equipment_type="other", name="Rejected"))
    assert caught.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT and caught.value.details == {"reason": "type_locked"}
    assert devices.get(camera.id) == before and not committed_change_scopes
    saved = devices.update(camera.id, EquipmentPatch(expected_version=1, equipment_type="camera", name="Edited"))
    assert saved.confirmed_write_result.name == "Edited" and not saved.confirmed_write_result.type_change_allowed
    assert saved.confirmed_write_result.usage_summary == before.usage_summary


def test_status_changes_keep_inactive_setup_and_membership(setups, devices, camera, attach_setup, committed_change_scopes):
    setup_id = attach_setup(camera.id, status="inactive")
    before = setups.get(setup_id)
    for version, status in enumerate(("inactive", "active"), 1):
        changed = devices.update(camera.id, EquipmentPatch(expected_version=version, status=status)).confirmed_write_result
        assert changed.status == status and changed.row_version == version + 1
        assert devices.get(camera.id) == changed
        group = setups.get(setup_id)
        assert (group.status, group.row_version) == ("inactive", before.row_version)
        assert group.components[0].equipment.status == status
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT] * 2
