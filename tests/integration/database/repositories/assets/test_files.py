"""Exercise asset-owned file lookups and sparse position pagination."""

from astrophoto.database.repositories.assets import (
    get_asset_file,
    get_asset_record,
    list_asset_files,
)
from astrophoto.database.repositories.assets.files import load_asset_file_totals


def test_file_reads_are_always_scoped_to_asset(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Reject a managed file when requested through another asset."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        selected_file_record = get_asset_file(database_read_session, 1, 1)
        wrong_owner_file = get_asset_file(database_read_session, 2, 1)
        assert selected_file_record is not None
        original_file_name = selected_file_record.managed_file_original_filename
    assert original_file_name == "Light_%1.fit"
    assert wrong_owner_file is None


def test_file_page_uses_original_sparse_positions_and_whole_asset_counts(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Keep sparse positions while returning whole-asset file counts."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        selected_asset_record = get_asset_record(database_read_session, 1)
        assert selected_asset_record is not None
        file_page_result = list_asset_files(
            database_read_session,
            selected_asset_record,
            starting_file_position=2,
            maximum_item_count=1,
        )
        file_position_indices = [selected_file_record.managed_file_position for selected_file_record in file_page_result.page_item_records]
    assert file_page_result.asset_record_id == 1
    assert file_page_result.asset_row_version == 1
    assert file_position_indices == [3]
    assert file_page_result.next_page_cursor is None
    assert file_page_result.matched_record_count == 3
    assert file_page_result.excluded_file_count == 1


def test_file_cursor_excludes_position_zero(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Start a cursor page strictly after the supplied file position."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        selected_asset_record = get_asset_record(database_read_session, 1)
        assert selected_asset_record is not None
        file_page_result = list_asset_files(
            database_read_session,
            selected_asset_record,
            after_file_position=0,
            maximum_item_count=1,
        )
        file_position_indices = [selected_file_record.managed_file_position for selected_file_record in file_page_result.page_item_records]
    assert file_position_indices == [1]
    assert file_page_result.next_page_cursor == 1
    assert file_page_result.matched_record_count == 3


def test_file_totals_match_file_page_counts(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Use the shared file aggregates for totals and paged counts."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        selected_asset_record = get_asset_record(database_read_session, 1)
        assert selected_asset_record is not None
        file_page_result = list_asset_files(database_read_session, selected_asset_record)
        (
            asset_file_count,
            asset_excluded_count,
            asset_size_bytes,
            asset_has_matrix_format,
        ) = load_asset_file_totals(database_read_session, 1)
    assert asset_file_count == file_page_result.matched_record_count == 3
    assert asset_excluded_count == file_page_result.excluded_file_count == 1
    assert asset_size_bytes == 600
    assert asset_has_matrix_format is False
