"""Exercise setup search, member loading, and membership replacement behavior."""

from unittest.mock import Mock

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from astrophoto.database.models import EquipmentProfileRecord, EquipmentSetupRecord
from astrophoto.database.repositories.equipment.setups import (
    list_setup_profile_page,
    load_setup_members,
    replace_setup_members,
)
from astrophoto.domain.equipment import normalize_search_name_key


@pytest.mark.parametrize(
    ("search_keyword_value", "expected_setup_names"),
    [
        ("zULu", ["Zulu"]),
        ("main", ["Zulu"]),
        ("ASI2600", ["Gamma", "Zulu"]),
        ("RETired", ["Zulu"]),
        ("Backup", ["Gamma"]),
        ("STRASSE_%", ["Zulu"]),
        ("private note", []),
    ],
)
def test_search_counts_parents_and_includes_inactive_members(
    equipment_query_catalog,
    search_keyword_value,
    expected_setup_names,
):
    equipment_query_manager, _ = equipment_query_catalog
    with equipment_query_manager.open_read_session() as database_read_session:
        setup_profile_page = list_setup_profile_page(database_read_session, search_keyword_text=search_keyword_value)
        assert setup_profile_page.matched_record_count == len(expected_setup_names)
        assert [
            setup_profile_record.equipment_profile_name for setup_profile_record in setup_profile_page.page_item_records
        ] == expected_setup_names


def test_filtered_page_keeps_unmatched_members_in_role_order(equipment_query_catalog):
    equipment_query_manager, equipment_catalog_records = equipment_query_catalog
    with equipment_query_manager.open_read_session() as database_read_session:
        filtered_setup_page = list_setup_profile_page(
            database_read_session,
            search_keyword_text="ASI2600",
            profile_sort_direction="asc",
            requested_page_item_count=1,
        )
        assert filtered_setup_page.matched_record_count == 2
        first_setup_record = filtered_setup_page.page_item_records[0]
        assert first_setup_record.equipment_profile_name == "Zulu"
        setup_member_records = load_setup_members(
            database_read_session,
            [first_setup_record.equipment_profile_id],
        )[equipment_catalog_records["Zulu"]]
        assert [setup_member_record.member_display_name for setup_member_record in setup_member_records] == [
            "Main",
            "镜筒",
            "B",
            "A",
            "Ha",
            "SII",
            "Focus",
        ]
        assert [setup_member_record.member_position_index for setup_member_record in setup_member_records] == [0, 0, 0, 1, 0, 1, 0]
        assert setup_member_records[5].member_profile_status == "inactive"
        second_setup_page = list_setup_profile_page(
            database_read_session,
            search_keyword_text="ASI2600",
            profile_sort_direction="asc",
            after_page_cursor=filtered_setup_page.next_page_cursor,
            requested_page_item_count=1,
        )
        assert second_setup_page.matched_record_count == 2
        assert second_setup_page.page_item_records[0].equipment_profile_name == "Gamma"
        assert second_setup_page.next_page_cursor is None
        inactive_setup_page = list_setup_profile_page(
            database_read_session,
            search_keyword_text="Main",
            profile_status_filter="inactive",
        )
        assert inactive_setup_page.page_item_records[0].equipment_profile_name == "Alpha"


def test_member_rename_updates_search_and_projection(isolated_transaction_manager, equipment_catalog_records):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        camera_profile_record = database_write_transaction.database_write_session.get(
            EquipmentProfileRecord, equipment_catalog_records["Main"]
        )
        camera_profile_record.equipment_profile_name = "New camera"
        camera_profile_record.equipment_name_key = normalize_search_name_key(camera_profile_record.equipment_profile_name)
    with isolated_transaction_manager.open_read_session() as database_read_session:
        previous_member_name_page = list_setup_profile_page(
            database_read_session,
            search_keyword_text="Main",
            profile_status_filter=None,
        )
        assert previous_member_name_page.matched_record_count == 0
        updated_member_name_page = list_setup_profile_page(
            database_read_session,
            search_keyword_text="new camera",
            profile_status_filter=None,
        )
        assert updated_member_name_page.matched_record_count == 2
        updated_setup_members = load_setup_members(database_read_session, [equipment_catalog_records["Zulu"]])[
            equipment_catalog_records["Zulu"]
        ]
        assert updated_setup_members[0].member_display_name == "New camera"


def test_replace_only_requested_roles_and_clear_an_empty_role(isolated_transaction_manager, equipment_catalog_records):
    target_setup_id = equipment_catalog_records["Zulu"]
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        replace_setup_members(
            database_write_transaction.database_write_session,
            target_setup_id,
            {
                "optical_accessory": [
                    equipment_catalog_records["A"],
                    equipment_catalog_records["B"],
                ],
                "filter": [],
            },
        )
        replace_setup_members(database_write_transaction.database_write_session, target_setup_id, {})
        current_setup_members = load_setup_members(database_write_transaction.database_write_session, [target_setup_id])[target_setup_id]
        assert [setup_member_record.member_display_name for setup_member_record in current_setup_members] == [
            "Main",
            "镜筒",
            "A",
            "B",
            "Focus",
        ]
        assert [setup_member_record.member_position_index for setup_member_record in current_setup_members[2:4]] == [0, 1]
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert load_setup_members(database_read_session, [target_setup_id])[target_setup_id] == current_setup_members
        retired_setup_page = list_setup_profile_page(database_read_session, search_keyword_text="Retired")
        assert retired_setup_page.matched_record_count == 0
        assert database_read_session.get(EquipmentProfileRecord, equipment_catalog_records["SII"]) is not None


def test_failed_insert_restores_all_replaced_roles_and_parent(isolated_transaction_manager, equipment_catalog_records):
    target_setup_id = equipment_catalog_records["Zulu"]
    with isolated_transaction_manager.open_read_session() as database_read_session:
        original_setup_members = load_setup_members(database_read_session, [target_setup_id])
    with (
        pytest.raises(IntegrityError),
        isolated_transaction_manager.open_write_transaction() as database_write_transaction,
    ):
        database_write_transaction.database_write_session.get(
            EquipmentSetupRecord,
            target_setup_id,
        ).profile_row_version += 1
        replace_setup_members(
            database_write_transaction.database_write_session,
            target_setup_id,
            {
                "filter": [equipment_catalog_records["Ha"]],
                "optical_accessory": [
                    equipment_catalog_records["A"],
                    equipment_catalog_records["A"],
                ],
            },
        )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert load_setup_members(database_read_session, [target_setup_id]) == original_setup_members
        assert database_read_session.get(EquipmentSetupRecord, target_setup_id).profile_row_version == 1


def test_empty_page_needs_no_member_query():
    forbidden_query_session = Mock(spec_set=Session)
    assert load_setup_members(forbidden_query_session, []) == {}
    assert not forbidden_query_session.mock_calls
