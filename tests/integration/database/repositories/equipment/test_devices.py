"""Exercise device profile filters, batch lookups, and rename behavior."""

import pytest

from astrophoto.database.models import EquipmentProfileRecord
from astrophoto.database.repositories.equipment.devices import (
    get_devices_by_ids,
    get_devices_by_name_keys,
    list_device_profile_page,
)
from astrophoto.domain.equipment import normalize_search_name_key


@pytest.mark.parametrize(
    ("equipment_type_value", "expected_device_names"),
    [
        ("camera", ["Main"]),
        ("primary_optics", ["镜筒"]),
        ("optical_accessory", ["B", "A"]),
        ("filter", ["Ha"]),
        ("other", ["Focus"]),
    ],
)
def test_active_type_filter(
    isolated_transaction_manager,
    equipment_catalog_records,
    equipment_type_value,
    expected_device_names,
):
    with isolated_transaction_manager.open_read_session() as database_read_session:
        device_profile_page = list_device_profile_page(database_read_session, device_equipment_type=equipment_type_value)
        assert [
            device_profile_record.equipment_profile_name for device_profile_record in device_profile_page.page_item_records
        ] == expected_device_names
        assert device_profile_page.matched_record_count == len(expected_device_names)


def test_same_model_has_independent_ids_and_status(isolated_transaction_manager, equipment_catalog_records):
    with isolated_transaction_manager.open_read_session() as database_read_session:
        matching_device_page = list_device_profile_page(
            database_read_session,
            search_keyword_text="asi2600",
            device_equipment_type="camera",
            profile_status_filter=None,
        )
        assert [device_profile_record.equipment_profile_id for device_profile_record in matching_device_page.page_item_records] == [
            equipment_catalog_records["Backup"],
            equipment_catalog_records["Main"],
        ]
        inactive_device_page = list_device_profile_page(
            database_read_session,
            device_equipment_type="camera",
            profile_status_filter="inactive",
        )
        assert [device_profile_record.equipment_profile_name for device_profile_record in inactive_device_page.page_item_records] == [
            "Backup"
        ]


def test_batch_lookup_preserves_inactive_and_missing_distinction(
    isolated_transaction_manager,
    equipment_catalog_records,
    business_read_observations,
):
    with isolated_transaction_manager.open_read_session() as database_read_session:
        observed_statement_list = business_read_observations(database_read_session)
        assert get_devices_by_ids(database_read_session, []) == {}
        assert get_devices_by_name_keys(database_read_session, []) == {}
        assert not observed_statement_list
        selected_equipment_ids = [equipment_catalog_records[selected_device_name] for selected_device_name in ("Main", "Backup", "A", "B")]
        resolved_device_records = get_devices_by_ids(database_read_session, [*selected_equipment_ids, 99999])
        assert set(resolved_device_records) == set(selected_equipment_ids)
        assert resolved_device_records[equipment_catalog_records["Backup"]].equipment_profile_status == "inactive"
        assert len(observed_statement_list) == 1
        resolved_name_records = get_devices_by_name_keys(
            database_read_session,
            [normalize_search_name_key("Main"), normalize_search_name_key("Backup"), normalize_search_name_key("Missing device")],
        )
        assert set(resolved_name_records) == {
            normalize_search_name_key("Main"),
            normalize_search_name_key("Backup"),
        }
        assert resolved_name_records[normalize_search_name_key("Backup")].equipment_profile_status == "inactive"
        assert len(observed_statement_list) == 2


def test_rename_uses_current_display_key(isolated_transaction_manager, equipment_catalog_records):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        updated_device_record = database_write_transaction.database_write_session.get(
            EquipmentProfileRecord, equipment_catalog_records["Main"]
        )
        updated_device_record.equipment_profile_name = "Straße  Main"
        updated_device_record.equipment_name_key = normalize_search_name_key(updated_device_record.equipment_profile_name)
    with isolated_transaction_manager.open_read_session() as database_read_session:
        renamed_device_page = list_device_profile_page(database_read_session, search_keyword_text="  STRASSE  main ")
        assert renamed_device_page.page_item_records[0].equipment_profile_id == equipment_catalog_records["Main"]
        empty_device_page = list_device_profile_page(database_read_session, search_keyword_text="strasse main")
        assert empty_device_page.matched_record_count == 0
        assert empty_device_page.page_item_records == []
        assert empty_device_page.next_page_cursor is None
