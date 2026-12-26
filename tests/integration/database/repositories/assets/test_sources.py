"""Exercise provenance ordering, reference pages and source deletion marking."""

from astrophoto.database.repositories.assets import (
    AssetSourceInput,
    append_asset_sources,
    list_asset_references,
    list_asset_sources,
    mark_source_deleted,
)


def test_sources_are_direct_ordered_provenance(
    provenance_query_manager,
):
    """Return direct provenance rows in position order."""
    with provenance_query_manager.open_read_session() as database_read_session:
        first_source_page = list_asset_sources(database_read_session, 2, maximum_item_count=1)
        following_source_page = list_asset_sources(
            database_read_session,
            2,
            after_source_position=first_source_page.next_page_cursor,
            maximum_item_count=1,
        )
        first_source_record = first_source_page.page_item_records[0]
        second_source_record = following_source_page.page_item_records[0]
        first_source_position = first_source_record.asset_source_position
        second_source_position = second_source_record.asset_source_position
        first_source_asset_id = first_source_record.source_asset_id
        first_source_file_id = first_source_record.source_file_id
    assert first_source_page.matched_record_count == 2
    assert following_source_page.matched_record_count == 2
    assert first_source_position == 0
    assert first_source_asset_id == 1
    assert first_source_file_id == 1
    assert first_source_page.next_page_cursor == 0
    assert second_source_position == 1
    assert following_source_page.next_page_cursor is None


def test_append_sources_uses_next_position_without_rewriting_existing(
    isolated_transaction_manager,
    asset_database_catalog,
    asset_source_provenance,
):
    """Append new provenance after the current maximum position."""
    with isolated_transaction_manager.open_write_transaction() as provenance_write_transaction:
        appended_source_records = append_asset_sources(
            provenance_write_transaction.database_write_session,
            2,
            [
                AssetSourceInput(
                    source_asset_id=3,
                    source_summary_payload={
                        "name": "Jupiter Video",
                        "media_type": "video",
                        "row_version": 1,
                    },
                )
            ],
        )
        appended_source_positions = [appended_source_record.asset_source_position for appended_source_record in appended_source_records]
        assert appended_source_positions == [2]
    with isolated_transaction_manager.open_read_session() as database_read_session:
        source_page_result = list_asset_sources(database_read_session, 2)
        source_asset_ids = [selected_source_record.source_asset_id for selected_source_record in source_page_result.page_item_records]
    assert source_page_result.matched_record_count == 3
    assert source_asset_ids == [1, 1, 3]


def test_reference_page_deduplicates_multiple_source_files_from_same_asset(
    provenance_query_manager,
):
    """Count and return one referenced result per distinct result asset."""
    with provenance_query_manager.open_read_session() as database_read_session:
        reference_page_result = list_asset_references(
            database_read_session,
            1,
            "derived_result",
            maximum_item_count=10,
        )
        unsupported_page_result = list_asset_references(
            database_read_session,
            1,
            "project",
            maximum_item_count=10,
        )
        assert reference_page_result is not None
        referenced_asset_ids = [
            referenced_asset_record.media_asset_id for referenced_asset_record in reference_page_result.page_item_records
        ]
    assert referenced_asset_ids == [2]
    assert reference_page_result.matched_record_count == 1
    assert reference_page_result.next_page_cursor is None
    assert unsupported_page_result is None


def test_reference_cursor_excludes_previous_result_but_counts_all_distinct_results(
    isolated_transaction_manager,
    asset_database_catalog,
    asset_source_provenance,
):
    """Keep the count independent of both duplicate frame references and the cursor."""
    with isolated_transaction_manager.open_write_transaction() as provenance_write_transaction:
        append_asset_sources(
            provenance_write_transaction.database_write_session,
            3,
            [AssetSourceInput(source_asset_id=1, source_summary_payload={"row_version": 1})],
        )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        first_result_page = list_asset_references(database_read_session, 1, "derived_result", maximum_item_count=1)
        assert first_result_page is not None
        assert [result_asset_record.media_asset_id for result_asset_record in first_result_page.page_item_records] == [2]
        assert first_result_page.next_page_cursor == 2
        last_result_page = list_asset_references(
            database_read_session,
            1,
            "derived_result",
            after_asset_id=first_result_page.next_page_cursor,
            maximum_item_count=1,
        )
        assert last_result_page is not None
        assert [result_asset_record.media_asset_id for result_asset_record in last_result_page.page_item_records] == [3]
        assert last_result_page.next_page_cursor is None
        assert first_result_page.matched_record_count == last_result_page.matched_record_count == 2


def test_deleted_source_marks_only_the_selected_frame_or_remaining_sources(
    isolated_transaction_manager,
    asset_database_catalog,
    asset_source_provenance,
):
    """Mark one selected source file before remaining active sources."""
    with isolated_transaction_manager.open_write_transaction() as deletion_write_transaction:
        assert mark_source_deleted(deletion_write_transaction.database_write_session, 1, source_file_id=1) == 1
        assert mark_source_deleted(deletion_write_transaction.database_write_session, 1) == 1
        assert mark_source_deleted(deletion_write_transaction.database_write_session, 1) == 0
    with isolated_transaction_manager.open_read_session() as database_read_session:
        source_page_result = list_asset_sources(database_read_session, 2)
        source_deletion_values = [
            selected_source_record.is_source_deleted for selected_source_record in source_page_result.page_item_records
        ]
    assert source_deletion_values == [True, True]
