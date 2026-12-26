"""Exercise literal profile search and cursor pagination boundaries."""

import pytest

from astrophoto.database.repositories.equipment.devices import list_device_profile_page
from astrophoto.database.repositories.equipment.setups import list_setup_profile_page


@pytest.mark.parametrize(
    ("search_keyword_value", "expected_profile_names"),
    [
        ("ASi2600", ["A", "Main"]),
        ("镜", ["镜筒"]),
        ("STRASSE", ["B"]),
        ("%", ["B"]),
        ("_", ["B"]),
        ("private note", []),
    ],
)
def test_literal_search_on_new_reader_and_writer_connections(
    isolated_transaction_manager,
    equipment_catalog_records,
    search_keyword_value,
    expected_profile_names,
):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        writer_device_page = list_device_profile_page(
            database_write_transaction.database_write_session,
            search_keyword_text=search_keyword_value,
        )
        assert [
            device_profile_record.equipment_profile_name for device_profile_record in writer_device_page.page_item_records
        ] == expected_profile_names
    with isolated_transaction_manager.open_read_session() as database_read_session:
        reader_device_page = list_device_profile_page(database_read_session, search_keyword_text=search_keyword_value)
        assert [
            device_profile_record.equipment_profile_name for device_profile_record in reader_device_page.page_item_records
        ] == expected_profile_names


@pytest.mark.parametrize(
    ("profile_query_function", "sort_field_value", "expected_profile_names"),
    [
        (
            list_device_profile_page,
            "created",
            ["Main", "镜筒", "A", "B", "Ha", "Focus"],
        ),
        (
            list_device_profile_page,
            "name",
            ["A", "B", "Focus", "Ha", "Main", "镜筒"],
        ),
        (list_setup_profile_page, "created", ["Zulu", "Gamma"]),
        (list_setup_profile_page, "name", ["Gamma", "Zulu"]),
    ],
)
@pytest.mark.parametrize("sort_direction_value", ["asc", "desc"])
def test_stable_pages_under_tied_timestamps(
    equipment_query_catalog,
    profile_query_function,
    sort_field_value,
    expected_profile_names,
    sort_direction_value,
):
    equipment_query_manager, _ = equipment_query_catalog
    ordered_profile_names = expected_profile_names[::-1] if sort_direction_value == "desc" else expected_profile_names
    after_page_cursor = None
    for expected_page_index, expected_profile_name in enumerate(ordered_profile_names):
        with equipment_query_manager.open_read_session() as database_read_session:
            profile_page_result = profile_query_function(
                database_read_session,
                profile_sort_field=sort_field_value,
                profile_sort_direction=sort_direction_value,
                after_page_cursor=after_page_cursor,
                requested_page_item_count=1,
            )
            assert [profile_listing_record.equipment_profile_name for profile_listing_record in profile_page_result.page_item_records] == [
                expected_profile_name
            ]
            assert profile_page_result.matched_record_count == len(ordered_profile_names)
            after_page_cursor = profile_page_result.next_page_cursor
            assert (after_page_cursor is None) == (expected_page_index == len(ordered_profile_names) - 1)
    with equipment_query_manager.open_read_session() as database_read_session:
        exhausted_profile_page = profile_query_function(
            database_read_session,
            profile_sort_field=sort_field_value,
            profile_sort_direction=sort_direction_value,
            after_page_cursor=(("龍龍", 999) if sort_direction_value == "asc" else ("", 1)),
        )
        assert exhausted_profile_page.page_item_records == []
        assert exhausted_profile_page.matched_record_count == len(ordered_profile_names)
        assert exhausted_profile_page.next_page_cursor is None


def test_exact_page_limit_returns_no_next_cursor(equipment_query_catalog):
    equipment_query_manager, equipment_catalog_records = equipment_query_catalog
    with equipment_query_manager.open_read_session() as database_read_session:
        exact_device_page = list_device_profile_page(
            database_read_session,
            profile_status_filter="active",
            profile_sort_field="created",
            profile_sort_direction="asc",
            requested_page_item_count=6,
        )
        assert [device_profile_record.equipment_profile_id for device_profile_record in exact_device_page.page_item_records] == [
            equipment_catalog_records[selected_device_name] for selected_device_name in ("Main", "镜筒", "A", "B", "Ha", "Focus")
        ]
        assert exact_device_page.matched_record_count == 6
        assert exact_device_page.next_page_cursor is None
        exact_setup_page = list_setup_profile_page(
            database_read_session,
            profile_status_filter="active",
            profile_sort_field="created",
            profile_sort_direction="asc",
            requested_page_item_count=2,
        )
        assert [setup_profile_record.equipment_profile_name for setup_profile_record in exact_setup_page.page_item_records] == [
            "Zulu",
            "Gamma",
        ]
        assert exact_setup_page.matched_record_count == 2
        assert exact_setup_page.next_page_cursor is None


@pytest.mark.parametrize(
    (
        "sort_direction_value",
        "excluded_record_id",
        "expected_device_names",
    ),
    [
        ("asc", 2, ["镜筒", "A", "B", "Ha", "Focus"]),
        ("desc", 7, ["Ha", "B", "A", "镜筒", "Main"]),
    ],
)
def test_tied_cursor_resumes_after_filtered_out_record(
    equipment_query_catalog,
    sort_direction_value,
    excluded_record_id,
    expected_device_names,
):
    equipment_query_manager, equipment_catalog_records = equipment_query_catalog
    tie_timestamp_cursor = (
        "2026-12-18T10:00:00.000000Z",
        excluded_record_id,
    )
    with equipment_query_manager.open_read_session() as database_read_session:
        resumed_device_page = list_device_profile_page(
            database_read_session,
            profile_status_filter="active",
            profile_sort_field="created",
            profile_sort_direction=sort_direction_value,
            after_page_cursor=tie_timestamp_cursor,
            requested_page_item_count=2,
        )
        assert [
            device_profile_record.equipment_profile_name for device_profile_record in resumed_device_page.page_item_records
        ] == expected_device_names[:2]
        assert resumed_device_page.matched_record_count == 6  # All active profiles, including those before the cursor.
        assert resumed_device_page.next_page_cursor == (
            "2026-12-18T10:00:00.000000Z",
            equipment_catalog_records[expected_device_names[1]],
        )


def test_empty_filtered_page_returns_zero_count_and_no_cursor(equipment_query_catalog):
    equipment_query_manager, _ = equipment_query_catalog
    with equipment_query_manager.open_read_session() as database_read_session:
        empty_device_page = list_device_profile_page(database_read_session, search_keyword_text="missing-device")
        assert empty_device_page.page_item_records == []
        assert empty_device_page.matched_record_count == 0
        assert empty_device_page.next_page_cursor is None
        empty_setup_page = list_setup_profile_page(database_read_session, search_keyword_text="missing-setup")
        assert empty_setup_page.page_item_records == []
        assert empty_setup_page.matched_record_count == 0
        assert empty_setup_page.next_page_cursor is None
