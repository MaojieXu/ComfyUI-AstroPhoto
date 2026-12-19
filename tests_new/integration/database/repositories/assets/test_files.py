from astrophoto_new.database.repositories.assets import get_file, list_files


def test_file_reads_are_always_scoped_to_asset(database, asset_catalog):
    with database.read() as session:
        found = get_file(session, 1, 1)
        wrong_owner = get_file(session, 2, 1)
        original_name = found.original_filename
    assert original_name == "Light_%1.fit"
    assert wrong_owner is None


def test_file_page_uses_original_sparse_positions_and_whole_asset_counts(database, asset_catalog):
    with database.read() as session:
        page = list_files(session, 1, start_position=2, limit=1)
        positions = [item.position for item in page.items]
    assert page.asset_id == 1
    assert page.row_version == 1
    assert positions == [3]
    assert page.next_key is None
    assert page.total == 3
    assert page.excluded_count == 1


def test_file_cursor_and_search_start_cannot_be_combined(database, asset_catalog):
    with database.read() as session:
        page = list_files(session, 1, after=0, limit=1)
        positions = [item.position for item in page.items]
    assert positions == [1]
    assert page.next_key == 1
    assert page.total == 3


def test_file_page_returns_none_for_missing_owner(database, asset_catalog):
    with database.read() as session:
        assert list_files(session, 999) is None
