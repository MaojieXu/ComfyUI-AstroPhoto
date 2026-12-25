"""Exercise asset query filters, statistics and keyset pagination."""

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as hypothesis_test_strategies

from astrophoto.database.models import MediaAssetRecord
from astrophoto.database.repositories.assets import (
    AssetPageKey,
    calculate_asset_statistics,
    find_asset_records_by_name,
    get_asset_record,
    list_asset_items,
)
from astrophoto.database.repositories.assets.files import load_asset_file_totals
from astrophoto.schemas.assets import AssetFilterInput


class ExpectedRollbackError(Exception):
    """Stop one generated database example after assertions and roll back writes."""


def test_id_name_lookup_returns_exact_candidates_across_media_types(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Resolve exact normalized names without confusing media types."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        selected_asset_record = get_asset_record(database_read_session, 2)
        name_candidate_page = find_asset_records_by_name(database_read_session, "jupiter video", 10)
        candidate_asset_ids = [candidate_asset_record.media_asset_id for candidate_asset_record in name_candidate_page.page_item_records]
        assert selected_asset_record is not None
        asset_record_name = selected_asset_record.media_asset_name
        assert get_asset_record(database_read_session, 999) is None
    assert asset_record_name == "Master Dark"
    assert name_candidate_page.matched_record_count == 1
    assert candidate_asset_ids == [3]
    assert name_candidate_page.next_page_cursor is None


def test_tri_state_calibration_filter_uses_is_null(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Treat undeclared and uncalibrated states as distinct predicates."""
    asset_filter_query = AssetFilterInput(calibration_state=["uncalibrated", "undeclared"])
    with isolated_transaction_manager.open_read_session() as database_read_session:
        filtered_asset_page = list_asset_items(
            database_read_session,
            asset_filter_query,
            asset_sort_field="name",
            asset_sort_direction="asc",
        )
        asset_record_ids = [
            selected_asset_item.selected_asset_record.media_asset_id for selected_asset_item in filtered_asset_page.page_item_records
        ]
    assert asset_record_ids == [4, 3, 1]
    assert filtered_asset_page.matched_record_count == 3


def test_file_search_is_literal_and_returns_first_matching_file(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Match percent characters literally and retain the earliest file."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        search_asset_page = list_asset_items(database_read_session, AssetFilterInput(q="LIGHT_%1"))
        matching_asset_item = search_asset_page.page_item_records[0]
        matched_file_record = matching_asset_item.matched_file_record
        assert matched_file_record is not None
        selected_asset_id = matching_asset_item.selected_asset_record.media_asset_id
    assert search_asset_page.matched_record_count == 1
    assert selected_asset_id == 1
    assert matched_file_record.file_record_id == 1
    assert matched_file_record.file_position_index == 0
    assert matched_file_record.original_file_name == "Light_%1.fit"


def test_asset_name_search_leaves_file_match_empty(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Do not report a file match when only the asset name matched."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        search_asset_page = list_asset_items(database_read_session, AssetFilterInput(q="ngc 7000"))
        asset_record_ids = [
            selected_asset_item.selected_asset_record.media_asset_id for selected_asset_item in search_asset_page.page_item_records
        ]
        matched_file_record = search_asset_page.page_item_records[0].matched_file_record
    assert asset_record_ids == [1]
    assert matched_file_record is None


def test_inventory_statistics_share_filters_and_count_excluded_files(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Aggregate the same filtered inventory while counting excluded files."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        statistics_total_record, statistics_group_records = calculate_asset_statistics(
            database_read_session,
            AssetFilterInput(),
            statistics_group_kind="filter",
        )
    assert (
        statistics_total_record.matched_asset_count,
        statistics_total_record.registered_file_count,
        statistics_total_record.excluded_file_count,
        statistics_total_record.registered_size_bytes,
    ) == (4, 6, 1, 2800)
    assert statistics_total_record.total_exposure_seconds == 840
    assert statistics_total_record.unexcluded_exposure_seconds == 660
    assert statistics_total_record.unknown_exposure_count == 1
    assert [
        (
            statistics_group_record.filter_record_id,
            statistics_group_record.matched_asset_count,
        )
        for statistics_group_record in statistics_group_records
    ] == [(None, 3), (2, 1)]


def test_statistics_unknown_state_can_be_selected_without_page_limit(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Compute undeclared-state totals without applying a page limit."""
    asset_filter_query = AssetFilterInput(calibration_state=["undeclared"])
    with isolated_transaction_manager.open_read_session() as database_read_session:
        statistics_total_record, statistics_group_records = calculate_asset_statistics(database_read_session, asset_filter_query)
    assert (
        statistics_total_record.matched_asset_count,
        statistics_total_record.registered_file_count,
        statistics_total_record.unknown_exposure_count,
    ) == (2, 2, 1)
    assert statistics_total_record.total_exposure_seconds is None
    assert statistics_total_record.unexcluded_exposure_seconds is None
    assert statistics_group_records == []


def test_captured_time_keyset_keeps_unknown_timestamps_last(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Continue after known capture timestamps before nullable rows."""
    asset_filter_query = AssetFilterInput()
    first_page_key = AssetPageKey(
        asset_sort_value="2026-12-19T21:00:00.000000Z",
        asset_record_id=1,
    )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        captured_asset_page = list_asset_items(
            database_read_session,
            asset_filter_query,
            asset_sort_field="captured",
            asset_sort_direction="asc",
            maximum_item_count=1,
        )
        following_asset_page = list_asset_items(
            database_read_session,
            asset_filter_query,
            asset_sort_field="captured",
            asset_sort_direction="asc",
            asset_page_key=first_page_key,
            maximum_item_count=2,
        )
        page_asset_ids = [
            selected_asset_item.selected_asset_record.media_asset_id for selected_asset_item in captured_asset_page.page_item_records
        ]
        following_asset_ids = [
            selected_asset_item.selected_asset_record.media_asset_id for selected_asset_item in following_asset_page.page_item_records
        ]
    assert page_asset_ids == [1]
    assert captured_asset_page.next_page_cursor == first_page_key
    assert following_asset_ids == [2, 3]
    assert following_asset_page.next_page_cursor == AssetPageKey(
        asset_sort_value=None,
        asset_record_id=3,
    )


def test_id_direction_breaks_name_timestamp_ties_consistently(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Use asset identifier direction to break equal timestamp ties."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        first_asset_page = list_asset_items(
            database_read_session,
            AssetFilterInput(),
            asset_sort_field="created",
            asset_sort_direction="desc",
            maximum_item_count=2,
        )
        second_asset_page = list_asset_items(
            database_read_session,
            AssetFilterInput(),
            asset_sort_field="created",
            asset_sort_direction="desc",
            asset_page_key=first_asset_page.next_page_cursor,
            maximum_item_count=2,
        )
        first_asset_ids = [
            selected_asset_item.selected_asset_record.media_asset_id for selected_asset_item in first_asset_page.page_item_records
        ]
        second_asset_ids = [
            selected_asset_item.selected_asset_record.media_asset_id for selected_asset_item in second_asset_page.page_item_records
        ]
    assert first_asset_ids == [4, 3]
    assert second_asset_ids == [2, 1]
    assert first_asset_page.next_page_cursor == AssetPageKey(
        asset_sort_value="2026-12-20T10:00:00.000000Z",
        asset_record_id=3,
    )
    assert second_asset_page.next_page_cursor is None


def test_unknown_capture_times_continue_in_both_directions(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Page through unknown capture timestamps in either sort direction."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        for asset_sort_direction in ("asc", "desc"):
            next_asset_cursor = None
            collected_asset_ids = []
            for _ in range(4):
                asset_page_result = list_asset_items(
                    database_read_session,
                    AssetFilterInput(),
                    asset_sort_field="captured",
                    asset_sort_direction=asset_sort_direction,
                    asset_page_key=next_asset_cursor,
                    maximum_item_count=1,
                )
                collected_asset_ids.append(asset_page_result.page_item_records[0].selected_asset_record.media_asset_id)
                next_asset_cursor = asset_page_result.next_page_cursor
            assert next_asset_cursor is None
            assert collected_asset_ids == ([1, 2, 3, 4] if asset_sort_direction == "asc" else [1, 4, 3, 2])


def test_asset_pages_and_counts_avoid_nested_count_subqueries(
    isolated_transaction_manager,
    asset_database_catalog,
    select_statement_recorder,
):
    """Execute direct count queries while preserving cursor-independent totals."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        recorded_select_statements = select_statement_recorder(database_read_session)
        first_asset_page = list_asset_items(
            database_read_session,
            AssetFilterInput(),
            maximum_item_count=2,
        )
        following_asset_page = list_asset_items(
            database_read_session,
            AssetFilterInput(),
            asset_page_key=first_asset_page.next_page_cursor,
            maximum_item_count=2,
        )
        name_candidate_page = find_asset_records_by_name(database_read_session, "jupiter video", 10)
        normalized_sql_statements = [
            " ".join(executed_sql_statement.casefold().split()) for executed_sql_statement in recorded_select_statements
        ]
        count_sql_statements = [
            normalized_sql_statement
            for normalized_sql_statement in normalized_sql_statements
            if normalized_sql_statement.startswith("select count(*) as count_1 from assets")
        ]
    assert first_asset_page.matched_record_count == 4
    assert following_asset_page.matched_record_count == 4
    assert name_candidate_page.matched_record_count == 1
    assert len(count_sql_statements) == 3
    assert all("from (select" not in normalized_sql_statement for normalized_sql_statement in normalized_sql_statements)


@settings(
    derandomize=True,
    max_examples=10,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    generated_asset_specs=hypothesis_test_strategies.lists(
        hypothesis_test_strategies.tuples(
            hypothesis_test_strategies.sampled_from(("image", "sequence", "video")),
            hypothesis_test_strategies.none() | hypothesis_test_strategies.integers(1, 30),
            hypothesis_test_strategies.lists(
                hypothesis_test_strategies.tuples(
                    hypothesis_test_strategies.booleans(),
                    hypothesis_test_strategies.integers(1, 512),
                    hypothesis_test_strategies.sampled_from(("fits", "npy")),
                ),
                max_size=3,
            ),
        ),
        min_size=1,
        max_size=3,
    ),
    generated_page_item_count=hypothesis_test_strategies.integers(1, 3),
)
def test_asset_aggregates_match_generated_files_across_page_sizes(
    isolated_transaction_manager,
    managed_file_factory,
    generated_asset_specs,
    generated_page_item_count,
):
    """Match generated file facts in item, per-asset and aggregate queries."""
    try:
        with isolated_transaction_manager.open_write_transaction() as aggregate_write_transaction:
            aggregate_write_session = aggregate_write_transaction.database_write_session
            generated_timestamp_utc = "2026-12-20T10:00:00.000000Z"
            expected_file_facts_by_asset = {}
            created_asset_ids = []
            next_file_record_id = 1
            for (
                asset_index_number,
                generated_asset_specification,
            ) in enumerate(generated_asset_specs, start=1):
                (
                    asset_media_type,
                    asset_exposure_seconds,
                    generated_file_specifications,
                ) = generated_asset_specification
                created_asset_record = MediaAssetRecord(
                    media_asset_name=f"Generated Asset {asset_index_number}",
                    asset_name_key=f"generated asset {asset_index_number}",
                    asset_media_type=asset_media_type,
                    media_asset_origin="imported",
                    asset_frame_type=None,
                    media_asset_role="capture",
                    is_asset_calibrated=None,
                    asset_exposure_seconds=asset_exposure_seconds,
                    asset_row_version=1,
                    created_at_utc=generated_timestamp_utc,
                    updated_at_utc=generated_timestamp_utc,
                )
                aggregate_write_session.add(created_asset_record)
                aggregate_write_session.flush()
                created_asset_ids.append(created_asset_record.media_asset_id)
                registered_file_count = len(generated_file_specifications)
                excluded_file_count = sum(
                    1 for generated_file_specification in generated_file_specifications if generated_file_specification[0]
                )
                registered_size_bytes = sum(
                    generated_file_specification[1] for generated_file_specification in generated_file_specifications
                )
                file_format_names = [generated_file_specification[2] for generated_file_specification in generated_file_specifications]
                expected_file_facts_by_asset[created_asset_record.media_asset_id] = (
                    registered_file_count,
                    excluded_file_count,
                    registered_size_bytes,
                    file_format_names,
                )
                for (
                    file_position_index,
                    generated_file_specification,
                ) in enumerate(generated_file_specifications):
                    (
                        is_file_excluded,
                        file_size_bytes,
                        file_format_name,
                    ) = generated_file_specification
                    aggregate_write_session.add(
                        managed_file_factory(
                            file_record_id=next_file_record_id,
                            asset_record_id=created_asset_record.media_asset_id,
                            file_position_index=file_position_index,
                            original_file_name=(f"Generated_{asset_index_number}_{file_position_index}.{file_format_name}"),
                            stored_file_name=(f"Generated_{asset_index_number}_{file_position_index}.{file_format_name}"),
                            file_size_bytes=file_size_bytes,
                            is_file_excluded=is_file_excluded,
                            file_format_name=file_format_name,
                        )
                    )
                    next_file_record_id += 1
                aggregate_write_session.flush()

            collected_asset_items = []
            next_asset_cursor = None
            while True:
                asset_page_result = list_asset_items(
                    aggregate_write_session,
                    AssetFilterInput(),
                    asset_sort_field="created",
                    asset_sort_direction="desc",
                    asset_page_key=next_asset_cursor,
                    maximum_item_count=generated_page_item_count,
                )
                assert asset_page_result.matched_record_count == len(generated_asset_specs)
                collected_asset_items.extend(asset_page_result.page_item_records)
                next_asset_cursor = asset_page_result.next_page_cursor
                if next_asset_cursor is None:
                    break

            assert len(collected_asset_items) == len(created_asset_ids)
            assert {collected_asset_item.selected_asset_record.media_asset_id for collected_asset_item in collected_asset_items} == set(
                created_asset_ids
            )
            for collected_asset_item in collected_asset_items:
                expected_file_facts = expected_file_facts_by_asset[collected_asset_item.selected_asset_record.media_asset_id]
                assert collected_asset_item.registered_file_count == expected_file_facts[0]
                assert collected_asset_item.excluded_file_count == expected_file_facts[1]
                assert collected_asset_item.registered_size_bytes == expected_file_facts[2]
                assert collected_asset_item.has_matrix_format == (bool(expected_file_facts[3]) and min(expected_file_facts[3]) == "npy")
                (
                    asset_file_count,
                    asset_excluded_count,
                    asset_size_bytes,
                    asset_has_matrix_format,
                ) = load_asset_file_totals(
                    aggregate_write_session,
                    collected_asset_item.selected_asset_record.media_asset_id,
                )
                assert asset_file_count == expected_file_facts[0]
                assert asset_excluded_count == expected_file_facts[1]
                assert asset_size_bytes == expected_file_facts[2]
                assert asset_has_matrix_format == (bool(expected_file_facts[3]) and min(expected_file_facts[3]) == "npy")

            statistics_total_record, statistics_group_records = calculate_asset_statistics(aggregate_write_session, AssetFilterInput())
            expected_total_file_count = sum(expected_file_facts[0] for expected_file_facts in expected_file_facts_by_asset.values())
            expected_excluded_file_count = sum(expected_file_facts[1] for expected_file_facts in expected_file_facts_by_asset.values())
            expected_total_size_bytes = sum(expected_file_facts[2] for expected_file_facts in expected_file_facts_by_asset.values())
            assert statistics_total_record.matched_asset_count == len(created_asset_ids)
            assert statistics_total_record.registered_file_count == expected_total_file_count
            assert statistics_total_record.excluded_file_count == expected_excluded_file_count
            assert statistics_total_record.registered_size_bytes == expected_total_size_bytes
            assert statistics_group_records == []
            raise ExpectedRollbackError
    except ExpectedRollbackError:
        pass
