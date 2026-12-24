"""Exercise equipment reverse lookups and setup basis projections."""

from astrophoto.database.repositories.assets import (
    get_equipment_asset_reference_count,
    list_equipment_usage_assets,
    load_equipment_basis,
)


def test_equipment_usage_deduplicates_direct_snapshot_links(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Return each matching asset once across direct and snapshot links."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        camera_asset_page = list_equipment_usage_assets(database_read_session, "camera", 1)
        filter_asset_page = list_equipment_usage_assets(database_read_session, "filter", 2)
        setup_asset_page = list_equipment_usage_assets(database_read_session, "equipment_setup", 1)
        camera_record_ids = [selected_asset_record.media_asset_id for selected_asset_record in camera_asset_page.page_item_records]
        filter_record_ids = [selected_asset_record.media_asset_id for selected_asset_record in filter_asset_page.page_item_records]
        setup_record_ids = [selected_asset_record.media_asset_id for selected_asset_record in setup_asset_page.page_item_records]
    assert camera_record_ids == [1, 2]
    assert camera_asset_page.matched_record_count == 2
    assert filter_record_ids == [1]
    assert setup_record_ids == [1]


def test_equipment_usage_count_remains_full_after_cursor(
    isolated_transaction_manager,
    asset_database_catalog,
    select_statement_recorder,
):
    """Keep the independent reference count across a paginated cursor."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        recorded_select_statements = select_statement_recorder(database_read_session)
        camera_asset_reference_count = get_equipment_asset_reference_count(database_read_session, "camera", 1)
        paged_asset_page = list_equipment_usage_assets(
            database_read_session,
            "camera",
            1,
            after_asset_id=1,
            maximum_item_count=1,
        )
        paged_record_ids = [selected_asset_record.media_asset_id for selected_asset_record in paged_asset_page.page_item_records]
        normalized_sql_statements = [
            " ".join(executed_sql_statement.casefold().split()) for executed_sql_statement in recorded_select_statements
        ]
        count_sql_statements = [
            normalized_sql_statement for normalized_sql_statement in normalized_sql_statements if "count(" in normalized_sql_statement
        ]
    assert camera_asset_reference_count == 2
    assert paged_record_ids == [2]
    assert paged_asset_page.matched_record_count == 2
    assert paged_asset_page.next_page_cursor is None
    assert count_sql_statements
    assert all("from (select" not in normalized_sql_statement for normalized_sql_statement in count_sql_statements)


def test_equipment_basis_returns_setup_members_without_profiles(
    isolated_transaction_manager,
    asset_database_catalog,
):
    """Keep inactive setup members while omitting unused profile collections."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        equipment_basis_snapshot = load_equipment_basis(database_read_session, 1)
        assert equipment_basis_snapshot.equipment_setup_record is not None
        selected_setup_id = equipment_basis_snapshot.equipment_setup_record.equipment_profile_id
        setup_member_records = equipment_basis_snapshot.equipment_setup_members_by_id[1]
        setup_member_ids = [setup_member_record.member_equipment_id for setup_member_record in setup_member_records]
        setup_member_statuses = [setup_member_record.member_profile_status for setup_member_record in setup_member_records]
    assert selected_setup_id == 1
    assert setup_member_ids == [1, 2]
    assert setup_member_statuses == ["active", "inactive"]
    assert not hasattr(equipment_basis_snapshot, "equipment")


def test_equipment_basis_absent_setup_skips_database_reads(
    isolated_transaction_manager,
    asset_database_catalog,
    select_statement_recorder,
):
    """Return an empty snapshot without querying when no setup is supplied."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        recorded_select_statements = select_statement_recorder(database_read_session)
        equipment_basis_snapshot = load_equipment_basis(database_read_session)
    assert equipment_basis_snapshot.equipment_setup_record is None
    assert equipment_basis_snapshot.equipment_setup_members_by_id == {}
    assert not recorded_select_statements


def test_equipment_basis_missing_setup_skips_member_query(
    isolated_transaction_manager,
    asset_database_catalog,
    select_statement_recorder,
):
    """Skip the member query when the requested setup does not exist."""
    with isolated_transaction_manager.open_read_session() as database_read_session:
        recorded_select_statements = select_statement_recorder(database_read_session)
        equipment_basis_snapshot = load_equipment_basis(database_read_session, 999)
        normalized_sql_statements = [
            " ".join(executed_sql_statement.casefold().split()) for executed_sql_statement in recorded_select_statements
        ]
    assert equipment_basis_snapshot.equipment_setup_record is None
    assert equipment_basis_snapshot.equipment_setup_members_by_id == {}
    assert len(normalized_sql_statements) == 1
    assert all("equipment_setup_members" not in normalized_sql_statement for normalized_sql_statement in normalized_sql_statements)
