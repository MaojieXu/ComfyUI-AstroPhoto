import pytest
from sqlalchemy import event

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import MediaAssetRecord
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentListInput, EquipmentPatch
from astrophoto.schemas.equipment_common import EquipmentUsageInput
from astrophoto.schemas.equipment_setup import SetupCreate, SetupListInput, SetupUsageInput


def test_signed_device_pages_keep_filter_and_status_scope(devices, camera, committed_change_scopes):
    other = devices.create(EquipmentCreate(name="Backup", product_name=camera.product_name, equipment_type="camera")).confirmed_write_result
    devices.create(EquipmentCreate(name="ASI2600 Filter", product_name="Ha", equipment_type="filter"))
    devices.update(other.id, EquipmentPatch(expected_version=1, status="inactive"))
    committed_change_scopes.clear()
    assert devices.list(EquipmentListInput()).total == 2
    assert devices.list(EquipmentListInput(status="inactive")).items[0].id == other.id
    query = EquipmentListInput(q="ASI2600", type="camera", status="all", limit=1, sort="name", direction="asc")
    first = devices.list(query)
    assert first.total == 2 and first.items[0].id == other.id
    assert first.next_cursor
    last = devices.list(query.model_copy(update={"after": first.next_cursor}))
    assert last.total == 2 and last.items[0].id == camera.id and last.next_cursor is None
    with pytest.raises(AstroPhotoError) as caught:
        devices.list(EquipmentListInput(after=first.next_cursor))
    assert caught.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert caught.value.details == {"fields": {"after": "invalid_cursor"}}
    assert not committed_change_scopes


def test_usage_cursor_is_bound_to_target_and_counts_inactive_setups(devices, camera, committed_change_scopes, attach_setup):
    zulu = attach_setup(camera.id, name="Zulu", status="inactive")
    alpha = attach_setup(camera.id, name="Alpha")
    first_id, second_id = sorted((zulu, alpha))
    other = devices.create(EquipmentCreate(name="Other", product_name="Model", equipment_type="camera")).confirmed_write_result
    committed_change_scopes.clear()
    assert [item.id for item in devices.get(camera.id).usage_summary] == [alpha, zulu]
    first = devices.usage(camera.id, EquipmentUsageInput(limit=1, relation="equipment_setup"))
    assert first.items[0].id == first_id and first.next_cursor
    query = EquipmentUsageInput(limit=1, relation="equipment_setup", after=first.next_cursor)
    last = devices.usage(camera.name, query)
    assert first.counts == last.counts == {"equipment_setup": 2}
    assert devices.deletion_impact(camera.id).counts == {"equipment_setup": 2, "asset": 0}
    assert last.items[0].id == second_id and last.next_cursor is None
    with pytest.raises(AstroPhotoError) as caught:
        devices.usage(other.name, query)
    assert caught.value.details == {"fields": {"after": "invalid_cursor"}}
    assert not committed_change_scopes


def test_no_current_usage_or_list_match_does_not_invent_rows(devices, camera, mark_used, committed_change_scopes):
    mark_used(camera.id)
    assert devices.get(camera.id).has_capture_references
    assert devices.usage(camera.id, EquipmentUsageInput()).model_dump() == {
        "counts": {"equipment_setup": 0},
        "items": [],
        "next_cursor": None,
    }
    assert devices.list(EquipmentListInput(q="absent")).model_dump() == {"total": 0, "items": [], "next_cursor": None}
    assert not committed_change_scopes


def test_setup_pages_search_inactive_members_once_and_keep_all_components(devices, setups, kit):
    devices.update(kit.optical_accessory_ids[0], EquipmentPatch(expected_version=1, product_name="ASI2600 adapter"))
    zulu = setups.create(kit.model_copy(update={"name": "Zulu"})).confirmed_write_result
    alpha = setups.create(kit.model_copy(update={"name": "Alpha"})).confirmed_write_result
    devices.update(kit.camera_id, EquipmentPatch(expected_version=1, status="inactive", name="Retired"))
    query = SetupListInput(q="ASI2600", limit=1, sort="name", direction="asc")
    first = setups.list(query)
    assert first.total == 2 and first.items[0].id == alpha.id
    assert first.items[0].summary.camera == "Retired"
    assert first.items[0].summary.filters == ["Ha", "SII"]
    assert not first.items[0].availability.available
    last = setups.list(SetupListInput(q="ASI2600", limit=1, sort="name", direction="asc", after=first.next_cursor))
    assert last.total == 2 and last.items[0].id == zulu.id and last.next_cursor is None
    assert setups.list(SetupListInput(q="retired")).total == 2
    assert setups.list(SetupListInput(q="Main")).total == 0
    assert setups.list(SetupListInput(q="Zulu")).total == 1
    cursor = devices.list(EquipmentListInput(limit=1)).next_cursor
    with pytest.raises(AstroPhotoError) as caught:
        setups.list(SetupListInput(after=cursor))
    assert caught.value.details == {"fields": {"after": "invalid_cursor"}}


def test_empty_setup_usage_rejects_unknown_cursor(setups, camera, attach_setup):
    key = attach_setup(camera.id, status="inactive")
    assert setups.usage(key, SetupUsageInput()).model_dump() == {"counts": {}, "items": [], "next_cursor": None}
    assert setups.list(SetupListInput()).total == 0
    assert setups.list(SetupListInput(status="inactive")).items[0].id == key
    assert setups.list(SetupListInput(status="all")).total == 1
    with pytest.raises(AstroPhotoError) as caught:
        setups.usage(key, SetupUsageInput(after="invalid"))
    assert caught.value.code is ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED
    assert caught.value.details == {"fields": {"after": "invalid_cursor"}}


def test_service_batch_reads_do_not_scale_with_setup_count(isolated_transaction_manager, setups, camera, kit):
    for index in range(50):
        setups.create(SetupCreate(name=f"Group {index}", camera_id=camera.id, filter_ids=kit.filter_ids))
    reads = []

    def observe(conn, cursor, statement, parameters, context, many):
        if statement.lstrip().upper().startswith("SELECT") and "equipment" in statement.lower():
            reads.append(statement)

    event.listen(isolated_transaction_manager._database_read_engine, "before_cursor_execute", observe)
    try:
        counts = []
        for limit in (1, 50):
            reads.clear()
            page = setups.list(SetupListInput(q="Group", limit=limit))
            assert len(page.items) == limit and page.total == 50
            assert all(row.summary.camera == camera.name and row.summary.filters == ["Ha", "SII"] for row in page.items)
            counts.append(len(reads))
        assert 0 < counts[0] == counts[1] <= 3
    finally:
        event.remove(isolated_transaction_manager._database_read_engine, "before_cursor_execute", observe)


def test_exact_name_uses_only_the_profile_key(devices, setups, camera):
    other = devices.create(EquipmentCreate(name="Straße", product_name="Main", equipment_type="camera")).confirmed_write_result
    devices.update(other.id, EquipmentPatch(expected_version=1, status="inactive"))
    setups.create(SetupCreate(name="Main rig", camera_id=camera.id))
    group = setups.create(SetupCreate(name="Straße", camera_id=camera.id)).confirmed_write_result
    assert devices.list(EquipmentListInput(exact_name="STRASSE")).total == 0
    matches = devices.list(EquipmentListInput(exact_name=" STRASSE ", status="all"))
    assert [row.id for row in matches.items] == [other.id]
    assert devices.list(EquipmentListInput(exact_name="Main", status="all")).total == 1
    assert setups.list(SetupListInput(exact_name="Main")).total == 0
    assert setups.list(SetupListInput(exact_name="STRASSE")).items[0].id == group.id


def test_usage_crosses_setup_and_asset_pages_without_skipping_or_repeating(isolated_transaction_manager, devices, camera, attach_setup):
    attach_setup(camera.id, name="Kit")
    with isolated_transaction_manager.open_write_transaction() as tx:
        for name in ("A", "B"):
            tx.database_write_session.add(
                MediaAssetRecord(
                    asset_media_type="image",
                    media_asset_origin="imported",
                    media_asset_name=name,
                    asset_name_key=name.lower(),
                    media_asset_role="capture",
                    media_asset_camera_id=camera.id,
                )
            )
    page = devices.usage(camera.id, EquipmentUsageInput(limit=1))
    assert page.counts == {"equipment_setup": 1, "asset": 2}
    assert page.items[0].relation == "equipment_setup"
    for name in ("A", "B"):
        assert page.next_cursor
        page = devices.usage(camera.id, EquipmentUsageInput(limit=1, after=page.next_cursor))
        assert [(row.relation, row.name) for row in page.items] == [("asset", name)]
    assert page.next_cursor is None
