"""Equipment-specific outcomes at the transaction and notification boundaries."""

from contextlib import contextmanager

import psycopg
import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import ChangeScope, Database
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPatch
from astrophoto.schemas.equipment_common import DeleteInput
from astrophoto.schemas.equipment_setup import SetupListInput, SetupPatch
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokens


@contextmanager
def commit_fault(database, monkeypatch, *, committed):
    attempts = []

    def fail(connection):
        """Inject the selected commit failure."""
        attempts.append("commit")
        if committed:
            connection.commit()
            raise psycopg.OperationalError("lost receipt")
        connection.rollback()
        raise psycopg.errors.LockNotAvailable("busy")

    # Only intercept the writer dialect belonging to this temporary database.
    with monkeypatch.context() as patch:
        patch.setattr(database._writer.dialect, "do_commit", fail)
        yield
    assert attempts == ["commit"]


@pytest.mark.parametrize("target", ["device", "setup"])
def test_unchanged_update_preserves_lookup_key_on_lost_receipt(database, devices, setups, camera, kit, notifications, monkeypatch, target):
    if target == "device":
        service, original, patch = devices, camera, EquipmentPatch(expected_version=1, name=camera.name)
    else:
        service, original = setups, setups.create(kit).confirmed_write_result
        patch = SetupPatch(expected_version=1, filter_ids=kit.filter_ids[::-1])
    notifications.clear()
    with commit_fault(database, monkeypatch, committed=True), pytest.raises(WriteUnconfirmedError) as caught:
        service.update(original.id, patch)
    assert caught.value.details == {"resource_id": original.id}
    assert service.get(original.id) == original
    assert not notifications


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_lost_receipt_allows_lookup_without_replay(database, devices, setups, kit, notifications, monkeypatch, operation):
    before = setups.create(kit).confirmed_write_result
    impact = setups.deletion_impact(before.id)
    notifications.clear()
    with commit_fault(database, monkeypatch, committed=True), pytest.raises(WriteUnconfirmedError) as caught:
        if operation == "create":
            devices.create(EquipmentCreate(name="New", product_name="New", equipment_type="other"))
        elif operation == "update":
            setups.update(before.id, SetupPatch(expected_version=1, name="Edited", filter_ids=[]))
        else:
            setups.delete(before.id, DeleteInput(expected_version=1, confirmation=impact.confirmation))
    assert not notifications
    assert caught.value.diagnostic.reason_code == "commit_outcome_unknown"
    key = caught.value.details["resource_id"]
    if operation == "create":
        assert devices.get(key).name == "New"
        assert devices.list(EquipmentListInput(q="New")).total == 1
    elif operation == "update":
        assert key == before.id
        item = setups.get(key)
        assert (item.name, item.row_version, item.summary.filters) == ("Edited", 2, [])
    else:
        assert key == before.id
        with pytest.raises(AstroPhotoError) as missing:
            setups.get(key)
        assert missing.value.code is ApplicationErrorCode.RESOURCE_NOT_FOUND
        assert not devices.get(kit.camera_id).usage_summary


def test_rejected_commit_rolls_back_parent_and_members_then_releases_writer(database, setups, kit, notifications, monkeypatch):
    before = setups.create(kit).confirmed_write_result
    notifications.clear()
    patch = SetupPatch(expected_version=1, name="Edited", optical_accessory_ids=kit.optical_accessory_ids[::-1])
    with commit_fault(database, monkeypatch, committed=False), pytest.raises(AstroPhotoError) as caught:
        setups.update(before.id, patch)
    assert caught.value.code is ApplicationErrorCode.DATABASE_BUSY
    assert caught.value.diagnostic.stage == "commit_database"
    assert setups.get(before.id) == before and not notifications
    assert setups.update(before.id, patch).confirmed_write_result.summary.accessories == ["B", "A"]
    assert notifications == [ChangeScope.EQUIPMENT]


def test_projection_failure_before_commit_rolls_back_all_changes(setups, kit, notifications, monkeypatch):
    before = setups.create(kit).confirmed_write_result
    notifications.clear()

    def reject(item, rows):
        assert item.row_version == 2 and not any(row.role == "filter" for row in rows)
        raise ValueError("invalid projection")

    with monkeypatch.context() as patch:
        patch.setattr("astrophoto.services.equipment.setups.setup_detail", reject)
        with pytest.raises(ValueError, match="invalid projection"):
            setups.update(before.id, SetupPatch(expected_version=1, name="Edited", filter_ids=[]))
    assert setups.get(before.id) == before and not notifications
    assert setups.update(before.id, SetupPatch(expected_version=1, notes="Recovered")).confirmed_write_result.row_version == 2


def test_failed_delivery_keeps_real_setup_receipt_and_visible_commit(database_path, setups, kit):
    before = setups.create(kit).confirmed_write_result
    observed = []

    def fail(scope):
        observed.append((scope, setups.get(before.id)))
        raise RuntimeError("delivery unavailable")

    database = Database(database_path, instance_id="first", on_change=fail)
    try:
        writer = EquipmentSetupService(database, EquipmentTokens("test", database.instance_id))
        result = writer.update(before.id, SetupPatch(expected_version=1, filter_ids=[]))
        assert isinstance(result, CommittedWriteReceipt)
        assert result.write_lookup_reference == {"resource_id": before.id}
        assert observed == [(ChangeScope.EQUIPMENT, result.confirmed_write_result)]
        assert result.confirmed_write_result.row_version == 2 and result.confirmed_write_result.summary.filters == []
        assert setups.list(SetupListInput()).total == 1
    finally:
        database.close()
