from astrophoto_new.database.repositories.assets import AssetPageKey, asset_statistics, find_by_name, get_asset, list_assets
from astrophoto_new.schemas.assets import AssetFilters


def test_id_name_lookup_returns_exact_candidates_across_media_types(database, asset_catalog):
    with database.read() as session:
        asset_name = get_asset(session, 2).name
        assert get_asset(session, 999) is None
        result = find_by_name(session, "jupiter video", 10)
        candidate_ids = [item.id for item in result.items]
    assert asset_name == "Master Dark"
    assert result.total == 1
    assert candidate_ids == [3]
    assert result.next_key is None


def test_tri_state_calibration_filter_uses_is_null(database, asset_catalog):
    query = AssetFilters(calibration_state=["uncalibrated", "undeclared"])
    with database.read() as session:
        page = list_assets(session, query, sort="name", direction="asc")
        asset_ids = [item.asset.id for item in page.items]
    assert asset_ids == [4, 3, 1]
    assert page.total == 3


def test_file_search_is_literal_and_returns_first_matching_file(database, asset_catalog):
    with database.read() as session:
        page = list_assets(session, AssetFilters(q="LIGHT_%1"))
        result = page.items[0]
        match = result.match
        asset_id = result.asset.id
    assert page.total == 1
    assert asset_id == 1
    assert match.file_id == 1
    assert match.position == 0
    assert match.name == "Light_%1.fit"


def test_asset_name_search_does_not_claim_a_file_match(database, asset_catalog):
    with database.read() as session:
        page = list_assets(session, AssetFilters(q="ngc 7000"))
        asset_ids = [item.asset.id for item in page.items]
        match = page.items[0].match
    assert asset_ids == [1]
    assert match is None


def test_inventory_statistics_share_filters_and_count_excluded_files(database, asset_catalog):
    with database.read() as session:
        totals, groups = asset_statistics(session, AssetFilters(), group_by="filter")
    assert (totals.asset_count, totals.file_count, totals.excluded_count, totals.size_bytes) == (4, 6, 1, 2800)
    assert totals.total_exposure_s == 840
    assert totals.unexcluded_exposure_s == 660
    assert totals.unknown_exposure_count == 1
    assert [(row.filter_id, row.asset_count) for row in groups] == [(None, 3), (2, 1)]


def test_statistics_unknown_state_can_be_selected_without_page_limit(database, asset_catalog):
    query = AssetFilters(calibration_state=["undeclared"])
    with database.read() as session:
        totals, groups = asset_statistics(session, query)
    assert (totals.asset_count, totals.file_count, totals.unknown_exposure_count) == (2, 2, 1)
    assert totals.total_exposure_s is None
    assert totals.unexcluded_exposure_s is None
    assert groups == []


def test_captured_time_keyset_keeps_unknown_timestamps_last(database, asset_catalog):
    filters = AssetFilters()
    first_key = AssetPageKey("2026-12-19T21:00:00.000000Z", 1)
    with database.read() as session:
        page = list_assets(session, filters, sort="captured", direction="asc", limit=1)
        following = list_assets(session, filters, sort="captured", direction="asc", after=first_key, limit=2)
        page_ids = [item.asset.id for item in page.items]
        following_ids = [item.asset.id for item in following.items]
    assert page_ids == [1]
    assert page.next_key == first_key
    assert following_ids == [2, 3]
    assert following.next_key == AssetPageKey(None, 3)


def test_id_direction_breaks_name_timestamp_ties_consistently(database, asset_catalog):
    with database.read() as session:
        first = list_assets(session, AssetFilters(), sort="created", direction="desc", limit=2)
        second = list_assets(session, AssetFilters(), sort="created", direction="desc", after=first.next_key, limit=2)
        first_ids = [item.asset.id for item in first.items]
        second_ids = [item.asset.id for item in second.items]
    assert first_ids == [4, 3]
    assert second_ids == [2, 1]
    assert first.next_key == AssetPageKey("2026-12-20T10:00:00.000000Z", 3)
    assert second.next_key is None


def test_unknown_capture_times_continue_in_both_directions(database, asset_catalog):
    with database.read() as session:
        for direction in ("asc", "desc"):
            cursor = None
            ids = []
            for _ in range(4):
                page = list_assets(session, AssetFilters(), sort="captured", direction=direction, after=cursor, limit=1)
                ids.append(page.items[0].asset.id)
                cursor = page.next_key
            assert cursor is None
            assert ids == ([1, 2, 3, 4] if direction == "asc" else [1, 4, 3, 2])
