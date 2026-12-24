import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto.schemas.equipment_setup import SetupCreate, SetupListInput, SetupPatch


def test_replacement_loads_only_new_device_and_releases_previous_reference(devices, setups, kit):
    original = setups.create(kit).confirmed_write_result
    other = devices.create(EquipmentCreate(name="Replacement", product_name="New", equipment_type="camera")).confirmed_write_result
    loaded = []

    def observe(session, instance):
        if isinstance(instance, EquipmentProfileRecord):
            loaded.append(instance.equipment_profile_id)

    event.listen(Session, "loaded_as_persistent", observe)
    try:
        changed = setups.update(original.id, SetupPatch(expected_version=1, camera_id=other.id)).confirmed_write_result
    finally:
        event.remove(Session, "loaded_as_persistent", observe)
    assert loaded == [other.id]
    assert changed.components[0].equipment.id == other.id
    assert devices.get(kit.camera_id).type_change_allowed
    assert not devices.get(other.id).type_change_allowed


def test_minimal_setup_and_same_configuration_have_independent_identities(devices, setups, camera, committed_change_scopes):
    receipt = setups.create(SetupCreate(name=camera.name, camera_id=camera.id))
    assert isinstance(receipt, CommittedWriteReceipt)
    first = receipt.confirmed_write_result
    assert receipt.write_lookup_reference == {"resource_id": first.id}
    assert (first.status, first.row_version, first.has_capture_references) == ("active", 1, False)
    assert first.summary.primary_optics is None and first.availability.available
    assert [row.equipment.id for row in first.components] == [camera.id]
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    second = setups.create(SetupCreate(name="Copy", camera_id=camera.id)).confirmed_write_result
    assert first.id != second.id and first.components == second.components
    item = devices.get(camera.id)
    assert not item.type_change_allowed
    assert [ref.id for ref in item.usage_summary] == [second.id, first.id]
    assert setups.get(first.id) == first


def test_inactive_name_is_reserved_and_conflicting_rename_preserves_members(setups, kit, committed_change_scopes):
    first = setups.create(kit).confirmed_write_result
    setups.update(first.id, SetupPatch(expected_version=1, status="inactive"))
    other = setups.create(kit.model_copy(update={"name": "Other"})).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as creating:
        setups.create(kit.model_copy(update={"name": "NIGHT"}))
    with pytest.raises(AstroPhotoError) as editing:
        setups.update(other.id, SetupPatch(expected_version=1, name=" night ", filter_ids=[]))
    for error in (creating, editing):
        assert error.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert error.value.details == {"reason": "name_taken"}
    assert setups.get(other.id) == other and not committed_change_scopes


@pytest.mark.parametrize(
    ("field", "reason"), [("camera_id", "invalid_value"), ("primary_optics_id", "missing_equipment"), ("filter_ids", "duplicate")]
)
def test_invalid_member_prevents_insert_and_partial_updates(setups, kit, committed_change_scopes, field, reason):
    bad = {"camera_id": kit.filter_ids[0], "primary_optics_id": 99999, "filter_ids": [kit.filter_ids[0]] * 2}
    fields = {field: bad[field]}
    if field == "camera_id":
        fields["filter_ids"] = []
    with pytest.raises(AstroPhotoError) as creating:
        setups.create(SetupCreate.model_validate({**kit.model_dump(), **fields}))
    assert setups.list(SetupListInput()).total == 0 and not committed_change_scopes
    original = setups.create(kit).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as editing:
        setups.update(original.id, SetupPatch(expected_version=1, notes="Rejected", **fields))
    for error in (creating, editing):
        assert error.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
        assert error.value.details == {"fields": {field: reason}}
    assert setups.get(original.id) == original and not committed_change_scopes


def test_multi_role_patch_round_trip_and_usage_release(devices, setups, kit, committed_change_scopes):
    original = setups.create(kit).confirmed_write_result
    assert original.summary.accessories == ["A", "B"]
    assert [c.role for c in original.components] == [
        "camera",
        "primary_optics",
        "optical_accessory",
        "optical_accessory",
        "filter",
        "filter",
        "other",
        "other",
    ]
    committed_change_scopes.clear()
    receipt = setups.update(
        original.id,
        SetupPatch(
            expected_version=1,
            name="New",
            notes="Site",
            primary_optics_id=None,
            optical_accessory_ids=kit.optical_accessory_ids[::-1],
            filter_ids=[],
            other_ids=kit.other_ids[::-1],
        ),
    )
    saved = receipt.confirmed_write_result
    assert receipt.write_lookup_reference == {"resource_id": original.id}
    assert saved == setups.get(original.id)
    assert saved.row_version == 2 and saved.name == "New" and saved.notes == "Site"
    assert saved.summary.primary_optics is None and saved.summary.filters == []
    assert saved.summary.accessories == ["B", "A"] and saved.summary.others == ["Wheel", "Focus"]
    for key in (kit.primary_optics_id, *kit.filter_ids):
        item = devices.get(key)
        assert item.type_change_allowed and not item.usage_summary
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


def test_only_ordered_roles_change_version_and_stale_equal_write_fails(setups, kit, committed_change_scopes):
    original = setups.create(kit).confirmed_write_result
    committed_change_scopes.clear()
    equal = SetupPatch(expected_version=1, name=kit.name, filter_ids=kit.filter_ids[::-1], other_ids=kit.other_ids[::-1])
    assert setups.update(original.id, equal) == original
    assert setups.get(original.id) == original and not committed_change_scopes
    reorder = SetupPatch(expected_version=1, optical_accessory_ids=kit.optical_accessory_ids[::-1])
    saved = setups.update(original.id, reorder).confirmed_write_result
    assert saved.row_version == 2 and saved.summary.accessories == ["B", "A"]
    with pytest.raises(AstroPhotoError) as caught:
        setups.update(original.id, reorder)
    assert caught.value.code is ApplicationErrorCode.REVISION_CONFLICT
    assert setups.get(original.id) == saved and committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]


@pytest.mark.parametrize("role", ["camera", "primary_optics", "optical_accessory"])
def test_used_core_requires_explicit_new_setup_and_preserves_original(role, setups, devices, kit, mark_used, committed_change_scopes):
    original = setups.create(kit).confirmed_write_result
    mark_used(original.id, model=EquipmentSetupRecord)
    before = setups.get(original.id)
    assert before.has_capture_references
    if role == "camera":
        fields = {
            "camera_id": devices.create(EquipmentCreate(name="New", product_name="New", equipment_type="camera")).confirmed_write_result.id
        }
    elif role == "primary_optics":
        fields = {"primary_optics_id": None}
    else:
        fields = {"optical_accessory_ids": kit.optical_accessory_ids[::-1]}
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as caught:
        setups.update(original.id, SetupPatch(expected_version=1, notes="Rejected", **fields))
    assert caught.value.code is ApplicationErrorCode.REVISION_CONFLICT and caught.value.details == {"reason": "save_as_required"}
    assert not committed_change_scopes
    copy = setups.create(kit.model_copy(update={"name": "Copy", **fields})).confirmed_write_result
    assert copy.id != original.id and not copy.has_capture_references and copy.row_version == 1
    assert setups.get(original.id) == before


def test_history_allows_metadata_status_and_optional_roles(setups, kit, mark_used):
    key = setups.create(kit).confirmed_write_result.id
    mark_used(key, model=EquipmentSetupRecord)
    result = setups.update(
        key, SetupPatch(expected_version=1, status="inactive", name="Edited", notes="Site", filter_ids=[], other_ids=[])
    ).confirmed_write_result
    assert result.row_version == 2 and result.has_capture_references
    assert result.summary.filters == result.summary.others == []
    assert result.notes == "Site" and result.name == "Edited" and result.status == "inactive"


def test_inactive_members_may_remain_but_cannot_be_added_or_copied(setups, devices, kit):
    first = setups.create(kit).confirmed_write_result
    for key in (kit.camera_id, kit.filter_ids[1]):
        devices.update(key, EquipmentPatch(expected_version=1, status="inactive"))
    retained = setups.update(first.id, SetupPatch(expected_version=1, notes="Keep")).confirmed_write_result
    assert retained.summary.filters == ["Ha", "SII"]
    for filters in (kit.filter_ids, kit.filter_ids[:1]):
        with pytest.raises(AstroPhotoError) as caught:
            setups.create(kit.model_copy(update={"name": "Copy", "filter_ids": filters}))
        assert caught.value.details == {"reason": "inactive_member"}
    removed = setups.update(first.id, SetupPatch(expected_version=2, filter_ids=kit.filter_ids[:1])).confirmed_write_result
    with pytest.raises(AstroPhotoError) as caught:
        setups.update(first.id, SetupPatch(expected_version=3, filter_ids=kit.filter_ids))
    assert caught.value.details == {"reason": "inactive_member"}
    assert setups.get(first.id) == removed


def test_current_availability_and_parent_status_are_independent(setups, devices, kit):
    group = setups.create(kit).confirmed_write_result
    core = [kit.camera_id, kit.primary_optics_id, kit.optical_accessory_ids[1]]
    for key in [*core, kit.filter_ids[0], kit.other_ids[0]]:
        devices.update(key, EquipmentPatch(expected_version=1, status="inactive"))
    blocked = setups.get(group.id)
    assert blocked.row_version == 1 and blocked.status == "active"
    assert [item.equipment_id for item in blocked.availability.blockers] == core
    assert [item.equipment_id for item in blocked.availability.warnings] == [kit.filter_ids[0], kit.other_ids[0]]
    setups.update(group.id, SetupPatch(expected_version=1, status="inactive"))
    devices.update(core[0], EquipmentPatch(expected_version=2, status="active"))
    restored = setups.update(group.id, SetupPatch(expected_version=2, status="active")).confirmed_write_result
    assert [item.equipment_id for item in restored.availability.blockers] == core[1:]
    for key in core[1:]:
        devices.update(key, EquipmentPatch(expected_version=2, status="active"))
    current = setups.get(group.id)
    assert current.row_version == 3 and current.availability.available and len(current.availability.warnings) == 2


def test_member_write_failure_rolls_back_already_flushed_parent_and_links(
    empty_database_endpoint, isolated_postgres_server, setups, kit, committed_change_scopes
):
    """Fail the second replacement insert without invalidating the original rows."""
    before = setups.create(kit).confirmed_write_result
    server, credentials = isolated_postgres_server
    with server.connect_postgres_database(
        credentials.database_administrator_password,
        is_administrator_login=True,
        target_database_name=empty_database_endpoint.target_database_name,
    ) as connection:
        connection.execute(
            "ALTER TABLE equipment_setup_members ADD CONSTRAINT fail_second_accessory "
            "CHECK (equipment_setup_link_role <> 'optical_accessory' OR equipment_setup_link_position <> 1) NOT VALID"
        )
    committed_change_scopes.clear()
    with pytest.raises(IntegrityError, match="fail_second_accessory"):
        setups.update(
            before.id, SetupPatch(expected_version=1, name="Rollback", filter_ids=[], optical_accessory_ids=kit.optical_accessory_ids[::-1])
        )
    assert setups.get(before.id) == before and not committed_change_scopes
