"""Exercise actual equipment transactions on separate PostgreSQL connections."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from sqlalchemy import event

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import ChangeScope, Database
from astrophoto.database.models import EquipmentSetup
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPatch
from astrophoto.schemas.equipment_common import DeleteInput
from astrophoto.schemas.equipment_setup import SetupCreate, SetupListInput, SetupPatch
from astrophoto.services.equipment import setups as setup_service
from astrophoto.services.equipment.devices import EquipmentService
from astrophoto.services.equipment.tokens import EquipmentTokens


@pytest.fixture
def database(database_path, notifications):
    # Normal races must wait for the winner, not fail immediately on lock contention.
    db = Database(database_path, instance_id="first", on_change=notifications.append)
    try:
        yield db
    finally:
        db.close()


def attempt(action):
    try:
        return action()
    except AstroPhotoError as error:
        return error


def race(left, right):
    start = Barrier(2, timeout=5)

    def run(action):
        start.wait()
        return attempt(action)

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(run, action) for action in (left, right)]
        results = [future.result(timeout=10) for future in futures]
    successes = [value for value in results if isinstance(value, CommittedWriteReceipt)]
    errors = [value for value in results if isinstance(value, AstroPhotoError)]
    assert len(successes) == len(errors) == 1, results
    return successes[0], errors[0]


def ordered(database, first, second):
    """Hold the first real transaction until a second connection attempts SELECT pg_advisory_xact_lock(1095980111)."""
    writer = database._writer
    committing, competing, release = Event(), Event(), Event()

    def pause(connection):
        if not committing.is_set():
            committing.set()
            assert release.wait(5)

    def entering(conn, cursor, statement, parameters, context, executemany):
        """Intercept transaction entry to control the order of concurrent writers."""
        if committing.is_set() and statement == "SELECT pg_advisory_xact_lock(1095980111)":
            competing.set()

    event.listen(writer, "commit", pause)
    event.listen(writer, "before_cursor_execute", entering)
    try:
        with ThreadPoolExecutor(2) as pool:
            winner = pool.submit(first)
            try:
                assert committing.wait(5)
                other = pool.submit(attempt, second)
                assert competing.wait(5)
            finally:
                release.set()
            return winner.result(timeout=10), other.result(timeout=10)
    finally:
        event.remove(writer, "commit", pause)
        event.remove(writer, "before_cursor_execute", entering)


@pytest.mark.parametrize("resource", ["device", "setup"])
def test_concurrent_folded_name_has_one_owner(resource, camera, devices, setups, notifications):
    if resource == "device":

        def create(name):
            return devices.create(EquipmentCreate(name=name, product_name="Model", equipment_type="filter"))
    else:

        def create(name):
            return setups.create(SetupCreate(name=name, camera_id=camera.id))

    saved, rejected = race(lambda: create("Straße"), lambda: create(" STRASSE "))
    assert rejected.code is ApplicationErrorCode.EQUIPMENT_CONFLICT and rejected.details == {"reason": "name_taken"}
    page = devices.list(EquipmentListInput(q="strasse")) if resource == "device" else setups.list(SetupListInput(q="strasse"))
    assert page.total == 1 and page.items[0].id == saved.confirmed_write_result.id
    assert saved.confirmed_write_result.row_version == 1 and notifications == [ChangeScope.EQUIPMENT]


def test_device_same_revision_has_one_effective_write(devices, camera, notifications):
    def rename(name):
        return devices.update(camera.id, EquipmentPatch(expected_version=1, name=name))

    saved, rejected = race(lambda: rename("Local"), lambda: rename("Remote"))
    assert rejected.code is ApplicationErrorCode.REVISION_CONFLICT
    assert devices.get(camera.id) == saved.confirmed_write_result
    assert saved.confirmed_write_result.row_version == 2 and notifications == [ChangeScope.EQUIPMENT]


def test_setup_member_and_parent_edits_share_one_revision(setups, kit, notifications):
    item = setups.create(kit).confirmed_write_result
    notifications.clear()
    saved, rejected = race(
        lambda: setups.update(item.id, SetupPatch(expected_version=1, notes="Site")),
        lambda: setups.update(item.id, SetupPatch(expected_version=1, optical_accessory_ids=kit.optical_accessory_ids[::-1])),
    )
    assert rejected.code is ApplicationErrorCode.REVISION_CONFLICT
    current = setups.get(item.id)
    assert current == saved.confirmed_write_result and current.row_version == 2
    assert (current.notes, current.summary.accessories) in [("Site", ["A", "B"]), (None, ["B", "A"])]
    assert notifications == [ChangeScope.EQUIPMENT]


@pytest.mark.parametrize("first", ["setup", "device"])
@pytest.mark.parametrize("change", ["correct", "retire", "delete"])
def test_membership_vs_device_write(database, devices, setups, camera, notifications, first, change):
    impact = devices.deletion_impact(camera.id)

    def build():
        return setups.create(SetupCreate(name="Night", camera_id=camera.id))

    def modify():
        if change == "delete":
            return devices.delete(camera.id, DeleteInput(expected_version=1, confirmation=impact.confirmation))
        patch = (
            EquipmentPatch(expected_version=1, equipment_type="filter")
            if change == "correct"
            else EquipmentPatch(expected_version=1, status="inactive")
        )
        return devices.update(camera.id, patch)

    if first == "setup":
        saved, later = ordered(database, build, modify)
        group = setups.get(saved.confirmed_write_result.id)
        assert group.row_version == 1 and group.components[0].equipment.id == camera.id
        current = devices.get(camera.id)
        assert current.equipment_type == "camera" and current.usage_summary[0].id == group.id
        if change == "retire":
            assert isinstance(later, CommittedWriteReceipt) and current.status == "inactive"
            assert group.status == "active" and not group.availability.available
            assert group.availability.blockers[0].code == "camera_inactive"
            assert notifications == [ChangeScope.EQUIPMENT] * 2
            return
        assert later.code is ApplicationErrorCode.EQUIPMENT_CONFLICT
        assert later.details == {"reason": "in_use" if change == "delete" else "type_locked"}
        assert current.row_version == 1
    else:
        _, later = ordered(database, modify, build)
        assert setups.list(SetupListInput(status="all")).total == 0
        if change == "retire":
            assert later.code is ApplicationErrorCode.EQUIPMENT_CONFLICT and later.details == {"reason": "inactive_member"}
            assert devices.get(camera.id).status == "inactive"
        else:
            assert later.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
            assert later.details == {"fields": {"camera_id": "missing_equipment" if change == "delete" else "invalid_value"}}
            if change == "delete":
                assert devices.list(EquipmentListInput(status="all")).total == 0
            else:
                assert devices.get(camera.id).equipment_type == "filter"
    assert notifications == [ChangeScope.EQUIPMENT]


def test_one_confirmation_can_delete_only_once(devices, camera, notifications):
    data = DeleteInput(expected_version=1, confirmation=devices.deletion_impact(camera.id).confirmation)
    saved, rejected = race(lambda: devices.delete(camera.id, data), lambda: devices.delete(camera.id, data))
    assert saved.confirmed_write_result.id == camera.id and rejected.code is ApplicationErrorCode.RESOURCE_NOT_FOUND
    assert devices.list(EquipmentListInput(status="all")).total == 0
    assert notifications == [ChangeScope.EQUIPMENT]


def test_member_retirement_does_not_expand_setup_deletion(database, devices, setups, kit, notifications):
    group = setups.create(kit).confirmed_write_result
    data = DeleteInput(expected_version=1, confirmation=setups.deletion_impact(group.id).confirmation)
    notifications.clear()
    _, deleted = ordered(
        database,
        lambda: devices.update(kit.camera_id, EquipmentPatch(expected_version=1, status="inactive")),
        lambda: setups.delete(group.id, data),
    )
    assert deleted.confirmed_write_result.id == group.id
    assert setups.list(SetupListInput()).total == 0
    camera = devices.get(kit.camera_id)
    assert camera.status == "inactive" and not camera.usage_summary
    assert notifications == [ChangeScope.EQUIPMENT] * 2


@pytest.mark.parametrize("first", ["history", "edit", "history_before_delete"])
def test_first_use_marker_is_checked_under_write_lock(database, setups, kit, mark_used, notifications, first):
    group = setups.create(kit).confirmed_write_result
    data = DeleteInput(expected_version=1, confirmation=setups.deletion_impact(group.id).confirmation)
    notifications.clear()

    def mark():
        mark_used(group.id, model=EquipmentSetup)

    def change():
        if first == "history_before_delete":
            return setups.delete(group.id, data)
        return setups.update(group.id, SetupPatch(expected_version=1, optical_accessory_ids=kit.optical_accessory_ids[::-1]))

    if first == "edit":
        saved, marked = ordered(database, change, mark)
        assert marked is None and saved.confirmed_write_result.row_version == 2
        current = setups.get(group.id)
        assert current.has_capture_references and current.summary.accessories == ["B", "A"]
        denied = attempt(lambda: setups.update(group.id, SetupPatch(expected_version=2, optical_accessory_ids=[])))
        assert notifications == [ChangeScope.EQUIPMENT]
    elif first == "history_before_delete":
        marked, deleted = ordered(database, mark, change)
        assert marked is None
        assert isinstance(deleted, CommittedWriteReceipt) and deleted.confirmed_write_result.id == group.id
        assert notifications == [ChangeScope.EQUIPMENT]
        with pytest.raises(AstroPhotoError) as missing:
            setups.get(group.id)
        assert missing.value.code is ApplicationErrorCode.RESOURCE_NOT_FOUND
        return
    else:
        _, denied = ordered(database, mark, change)
        current = setups.get(group.id)
        assert current.has_capture_references and current.components == group.components and current.row_version == 1
        assert not notifications
    assert denied.code is ApplicationErrorCode.REVISION_CONFLICT and denied.details == {"reason": "save_as_required"}


def test_setup_list_keeps_parent_and_member_snapshot(setups, kit, monkeypatch):
    group = setups.create(kit).confirmed_write_result
    parents_read, resume = Event(), Event()
    original = setup_service.load_setup_members

    def pause_reader(session, keys):
        if not parents_read.is_set():
            parents_read.set()
            assert resume.wait(5)
        return original(session, keys)

    monkeypatch.setattr(setup_service, "load_setup_members", pause_reader)
    with ThreadPoolExecutor(1) as pool:
        reader = pool.submit(setups.list, SetupListInput())
        try:
            assert parents_read.wait(5)
            setups.update(group.id, SetupPatch(expected_version=1, optical_accessory_ids=kit.optical_accessory_ids[::-1]))
        finally:
            resume.set()
        before = reader.result(timeout=5).items[0]
    after = setups.list(SetupListInput()).items[0]
    assert (before.row_version, before.summary.accessories) == (1, ["A", "B"])
    assert (after.row_version, after.summary.accessories) == (2, ["B", "A"])


def test_busy_is_distinct_from_a_revision_conflict_and_releases_connection(database, database_path, camera, notifications):
    impatient = Database(
        database_path, instance_id="first", settings=RuntimeDatabaseSettings(lock_timeout_seconds=0.025), on_change=notifications.append
    )
    try:
        devices = EquipmentService(impatient, EquipmentTokens("busy", impatient.instance_id))
        patch = EquipmentPatch(expected_version=1, notes="Retry explicitly")
        with database.write(), pytest.raises(AstroPhotoError) as caught:
            devices.update(camera.id, patch)
        assert caught.value.code is ApplicationErrorCode.DATABASE_BUSY and caught.value.diagnostic.stage == "begin_write"
        assert not notifications and devices.get(camera.id) == camera
        assert devices.update(camera.id, patch).confirmed_write_result.row_version == 2
        assert notifications == [ChangeScope.EQUIPMENT]
    finally:
        impatient.close()
