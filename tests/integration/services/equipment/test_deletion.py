import pytest
from pydantic import MISSING

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope
from astrophoto.database.models import EquipmentSetupRecord
from astrophoto.database.models.assets import MediaAssetRecord
from astrophoto.database.repositories.equipment.setups import replace_setup_members
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentPatch
from astrophoto.schemas.equipment_common import DeletedResource, DeleteInput, EquipmentUsageInput
from astrophoto.schemas.equipment_setup import SetupCreate, SetupPatch, SetupUsageInput


def confirmed(devices, item):
    impact = devices.deletion_impact(item.id)
    assert impact.id == item.id and impact.row_version == item.row_version
    assert impact.allowed and impact.counts == {"equipment_setup": 0, "asset": 0} and impact.blockers == []
    return DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation)


@pytest.mark.parametrize("inactive", [False, True])
def test_delete_releases_name_and_repeated_delete_finds_no_target(devices, camera, committed_change_scopes, inactive):
    if inactive:
        camera = devices.update(camera.id, EquipmentPatch(expected_version=1, status="inactive")).confirmed_write_result
        committed_change_scopes.clear()
    data = confirmed(devices, camera)
    assert devices.get(camera.id) == camera and not committed_change_scopes
    result = devices.delete(camera.id, data)
    assert result == CommittedWriteReceipt(DeletedResource(id=camera.id), {"resource_id": camera.id})
    for action in (lambda: devices.get(camera.id), lambda: devices.delete(camera.id, data)):
        with pytest.raises(AstroPhotoError) as caught:
            action()
        assert caught.value.code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    replacement = devices.create(EquipmentCreate(name=camera.name, product_name=camera.product_name, equipment_type="camera"))
    assert replacement.confirmed_write_result.id != camera.id


@pytest.mark.parametrize(
    ("group", "expected"),
    [
        ("active", ["equipment_setup"]),
        ("inactive", ["equipment_setup"]),
    ],
)
def test_new_dependency_after_preflight_blocks_old_confirmation(devices, camera, committed_change_scopes, attach_setup, group, expected):
    original = confirmed(devices, camera)
    if group:
        attach_setup(camera.id, status=group)
    before = devices.get(camera.id)
    impact = devices.deletion_impact(camera.id)
    assert not impact.allowed and impact.blockers == expected
    assert impact.counts == {"equipment_setup": int(group is not None), "asset": 0}
    assert impact.confirmation is MISSING and "confirmation" not in impact.model_dump()
    for token in (original.confirmation, "invalid"):
        with pytest.raises(AstroPhotoError) as caught:
            devices.delete(camera.id, DeleteInput(expected_version=1, confirmation=token))
        assert caught.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT and caught.value.details == {"reason": "in_use"}
    assert devices.get(camera.id) == before and not committed_change_scopes


def test_version_precedes_both_usage_and_confirmation_checks(devices, camera, committed_change_scopes, attach_setup):
    original = confirmed(devices, camera)
    devices.update(camera.id, EquipmentPatch(expected_version=1, notes="Changed"))
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as stale:
        devices.delete(camera.id, original)
    assert stale.value.code is ApplicationErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as wrong_scope:
        devices.delete(camera.id, DeleteInput(expected_version=2, confirmation=original.confirmation))
    assert wrong_scope.value.details == {"reason": "confirmation_invalid"}
    attach_setup(camera.id)
    with pytest.raises(AstroPhotoError) as used:
        devices.delete(camera.id, original)
    assert used.value.code is ApplicationErrorCode.REVISION_CONFLICT
    assert devices.get(camera.id).row_version == 2 and not committed_change_scopes


def test_confirmation_cannot_delete_another_device(devices, camera, committed_change_scopes):
    other = devices.create(EquipmentCreate(name="Other", product_name="Model", equipment_type="camera")).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as caught:
        devices.delete(other.id, confirmed(devices, camera))
    assert caught.value.details == {"reason": "confirmation_invalid"}
    assert devices.get(other.id) == other and not committed_change_scopes


def test_missing_target_precedes_version_cursor_and_token(devices, committed_change_scopes):
    key = 99999
    for action in (
        lambda: devices.get(key),
        lambda: devices.update(key, EquipmentPatch(expected_version=3, notes="Test")),
        lambda: devices.usage(key, EquipmentUsageInput(after="bad")),
        lambda: devices.deletion_impact(key),
        lambda: devices.delete(key, DeleteInput(expected_version=3, confirmation="bad")),
    ):
        with pytest.raises(AstroPhotoError) as caught:
            action()
        assert caught.value.code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    assert not committed_change_scopes


def setup_confirmation(setups, key):
    impact = setups.deletion_impact(key)
    assert impact.allowed and not impact.blockers and impact.counts == {"equipment_setup": 0, "asset": 0}
    return DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation)


@pytest.mark.parametrize("status", ["active", "inactive"])
def test_deleting_setup_preserves_shared_devices_even_after_member_status_change(devices, setups, kit, committed_change_scopes, status):
    original = setups.create(kit).confirmed_write_result
    other = setups.create(kit.model_copy(update={"name": "Other"})).confirmed_write_result
    if status == "inactive":
        setups.update(original.id, SetupPatch(expected_version=1, status=status))
    data = setup_confirmation(setups, original.id)
    devices.update(kit.camera_id, EquipmentPatch(expected_version=1, status="inactive"))
    committed_change_scopes.clear()
    assert setups.delete(original.id, data) == CommittedWriteReceipt(DeletedResource(id=original.id), {"resource_id": original.id})
    assert committed_change_scopes == [DatabaseChangeScope.EQUIPMENT]
    for component in original.components:
        item = devices.get(component.equipment.id)
        assert [ref.id for ref in item.usage_summary] == [other.id]
    assert len(setups.get(other.id).components) == len(original.components)
    for action in (
        lambda: setups.delete(original.id, data),
        lambda: setups.get(original.id),
        lambda: setups.usage(original.id, SetupUsageInput(after="invalid")),
    ):
        with pytest.raises(AstroPhotoError) as caught:
            action()
        assert caught.value.code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    devices.update(kit.camera_id, EquipmentPatch(expected_version=2, status="active"))
    assert setups.create(kit).confirmed_write_result.id != original.id


def test_setup_history_alone_does_not_block_deletion(setups, kit, mark_used, committed_change_scopes):
    original = setups.create(kit).confirmed_write_result
    data = setup_confirmation(setups, original.id)
    mark_used(original.id, model=EquipmentSetupRecord)
    committed_change_scopes.clear()
    impact = setups.deletion_impact(original.id)
    assert impact.blockers == [] and impact.allowed and impact.confirmation is not MISSING
    assert setups.usage(original.id, SetupUsageInput()).counts == {}
    assert setups.delete(original.id, data)
    assert committed_change_scopes


def test_device_history_alone_does_not_block_deletion(devices, camera, mark_used, committed_change_scopes):
    mark_used(camera.id)
    committed_change_scopes.clear()
    impact = devices.deletion_impact(camera.id)
    assert impact.allowed and impact.blockers == []
    assert impact.counts == {"equipment_setup": 0, "asset": 0}
    assert devices.delete(camera.id, confirmed(devices, camera))
    assert committed_change_scopes


def test_asset_reference_blocks_equipment_deletion(devices, camera, isolated_transaction_manager, committed_change_scopes):
    with isolated_transaction_manager.open_write_transaction() as tx:
        tx.database_write_session.add(
            MediaAssetRecord(
                asset_media_type="image",
                media_asset_origin="imported",
                media_asset_name="Observed",
                asset_name_key="observed",
                media_asset_role="capture",
                media_asset_camera_id=camera.id,
            )
        )
    committed_change_scopes.clear()
    impact = devices.deletion_impact(camera.id)
    assert devices.usage(camera.id, EquipmentUsageInput()).items[0].name == "Observed"
    assert not impact.allowed and impact.blockers == ["asset"]
    assert impact.counts == {"equipment_setup": 0, "asset": 1}
    assert impact.confirmation is MISSING
    with pytest.raises(AstroPhotoError) as caught:
        devices.delete(camera.id, DeleteInput(expected_version=camera.row_version, confirmation="invalid"))
    assert caught.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
    assert not committed_change_scopes


def test_asset_reference_blocks_setup_deletion(setups, camera, isolated_transaction_manager, committed_change_scopes):
    setup = setups.create(SetupCreate(name="Asset target", camera_id=camera.id)).confirmed_write_result
    with isolated_transaction_manager.open_write_transaction() as tx:
        tx.database_write_session.add(
            MediaAssetRecord(
                asset_media_type="image",
                media_asset_origin="imported",
                media_asset_name="Observed setup",
                asset_name_key="observed setup",
                media_asset_role="capture",
                equipment_setup_id=setup.id,
            )
        )
    committed_change_scopes.clear()
    impact = setups.deletion_impact(setup.id)
    assert setups.usage(setup.id, SetupUsageInput()).items[0].name == "Observed setup"
    assert not impact.allowed and impact.blockers == ["asset"]
    assert impact.counts == {"equipment_setup": 0, "asset": 1}
    assert impact.confirmation is MISSING
    with pytest.raises(AstroPhotoError) as caught:
        setups.delete(setup.id, DeleteInput(expected_version=setup.row_version, confirmation="invalid"))
    assert caught.value.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
    assert not committed_change_scopes


def test_setup_confirmation_binds_actual_members_even_without_a_version_change(
    isolated_transaction_manager, setups, kit, committed_change_scopes
):
    setup = setups.create(kit).confirmed_write_result
    data = setup_confirmation(setups, setup.id)
    # Isolate scope binding from the normal version check by changing only the links.
    with isolated_transaction_manager.open_write_transaction() as tx:
        replace_setup_members(tx.database_write_session, setup.id, {"filter": kit.filter_ids[:1]})
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as caught:
        setups.delete(setup.id, data)
    assert caught.value.details == {"reason": "confirmation_invalid"}
    assert setups.get(setup.id).summary.filters == ["Ha"]
    assert not committed_change_scopes


def test_setup_rejects_device_confirmation_and_stale_member_revision(setups, devices, camera, kit, committed_change_scopes):
    device_token = confirmed(devices, camera)
    setup = setups.create(SetupCreate(name="Night", camera_id=camera.id)).confirmed_write_result
    original = setup_confirmation(setups, setup.id)
    with pytest.raises(AstroPhotoError) as crossed:
        setups.delete(setup.id, device_token)
    assert crossed.value.details == {"reason": "confirmation_invalid"}
    changed = setups.update(setup.id, SetupPatch(expected_version=1, filter_ids=kit.filter_ids)).confirmed_write_result
    committed_change_scopes.clear()
    with pytest.raises(AstroPhotoError) as stale:
        setups.delete(setup.id, original)
    assert stale.value.code is ApplicationErrorCode.REVISION_CONFLICT
    with pytest.raises(AstroPhotoError) as bad:
        setups.delete(setup.id, DeleteInput(expected_version=2, confirmation=original.confirmation))
    assert bad.value.details == {"reason": "confirmation_invalid"}
    assert setups.get(setup.id) == changed and not committed_change_scopes
