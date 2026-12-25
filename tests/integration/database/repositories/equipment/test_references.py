"""Exercise current setup reference counts, summaries, and paged references."""

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.connection.engine import create_database_engine
from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
from astrophoto.database.repositories.equipment.references import (
    get_setup_reference_count,
    list_equipment_reference_page,
    list_setup_references,
)
from astrophoto.database.repositories.equipment.setups import replace_setup_members


def test_reference_orders_include_inactive_setups(isolated_transaction_manager, equipment_catalog_records):
    target_equipment_id = equipment_catalog_records["Main"]
    with isolated_transaction_manager.open_read_session() as database_read_session:
        setup_reference_names = [
            setup_reference_record.referenced_setup_name
            for setup_reference_record in list_setup_references(database_read_session, target_equipment_id)
        ]
        assert setup_reference_names == ["Alpha", "Zulu"]
        first_reference_page = list_equipment_reference_page(
            database_read_session,
            target_equipment_id,
            requested_page_item_count=1,
        )
        assert first_reference_page.matched_record_count == 2
        assert first_reference_page.next_page_cursor == equipment_catalog_records["Zulu"]
        assert [setup_reference_record.referenced_setup_name for setup_reference_record in first_reference_page.page_item_records] == [
            "Zulu"
        ]
        last_reference_page = list_equipment_reference_page(
            database_read_session,
            target_equipment_id,
            after_setup_id=first_reference_page.next_page_cursor,
            requested_page_item_count=1,
        )
        assert last_reference_page.matched_record_count == 2
        assert last_reference_page.next_page_cursor is None
        assert [setup_reference_record.referenced_setup_name for setup_reference_record in last_reference_page.page_item_records] == [
            "Alpha"
        ]
        end_reference_page = list_equipment_reference_page(
            database_read_session,
            target_equipment_id,
            after_setup_id=equipment_catalog_records["Alpha"],
        )
        assert end_reference_page.matched_record_count == 2
        assert end_reference_page.page_item_records == []
        assert end_reference_page.next_page_cursor is None
        exact_reference_page = list_equipment_reference_page(
            database_read_session,
            target_equipment_id,
            requested_page_item_count=2,
        )
        assert [setup_reference_record.referenced_setup_name for setup_reference_record in exact_reference_page.page_item_records] == [
            "Zulu",
            "Alpha",
        ]
        assert exact_reference_page.matched_record_count == 2
        assert exact_reference_page.next_page_cursor is None


def test_delete_and_remove_only_affect_current_membership(isolated_transaction_manager, equipment_catalog_records):
    target_equipment_id = equipment_catalog_records["Main"]
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        database_write_session = database_write_transaction.database_write_session
        database_write_session.delete(database_write_session.get(EquipmentSetupRecord, equipment_catalog_records["Zulu"]))
        database_write_session.flush()
        assert get_setup_reference_count(database_write_session, target_equipment_id) == 1
        assert [
            setup_reference_record.referenced_setup_name
            for setup_reference_record in list_setup_references(database_write_session, target_equipment_id)
        ] == ["Alpha"]
        assert not get_setup_reference_count(database_write_session, equipment_catalog_records["Ha"])
        database_write_session.get(
            EquipmentProfileRecord,
            equipment_catalog_records["Backup"],
        ).equipment_profile_status = "active"
        replace_setup_members(
            database_write_session,
            equipment_catalog_records["Alpha"],
            {"camera": [equipment_catalog_records["Backup"]]},
        )
        database_write_session.get(EquipmentProfileRecord, target_equipment_id).first_used_at_utc = "2026-12-18T10:00:00.000000Z"
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert not get_setup_reference_count(database_read_session, target_equipment_id)
        assert list_setup_references(database_read_session, target_equipment_id) == []
        empty_reference_page = list_equipment_reference_page(database_read_session, target_equipment_id)
        assert empty_reference_page.matched_record_count == 0
        assert empty_reference_page.page_item_records == []
        assert empty_reference_page.next_page_cursor is None


def test_broken_reference_query_is_not_an_empty_result(isolated_transaction_manager, empty_database_endpoint):
    admin_database_engine = create_database_engine(empty_database_endpoint)
    try:
        with admin_database_engine.begin() as admin_database_connection:
            admin_database_connection.exec_driver_sql("DROP TABLE equipment_setup_members")
    finally:
        admin_database_engine.dispose()
    with (
        pytest.raises(AstroPhotoError) as raised_application_error,
        isolated_transaction_manager.open_read_session() as database_read_session,
    ):
        get_setup_reference_count(database_read_session, 99999)
    assert raised_application_error.value.application_error_code == ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH
