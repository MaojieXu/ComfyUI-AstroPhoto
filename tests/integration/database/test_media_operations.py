"""Exercise durable media-operation rows, updates, cancellation and views."""

import pytest
from sqlalchemy.exc import IntegrityError

from astrophoto.database.models import MediaOperationItemRecord, MediaOperationRecord
from astrophoto.database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    find_media_operation,
    find_media_operation_by_preview,
    get_first_media_operation_item,
    get_media_operation,
    list_media_operation_items,
    list_media_operations,
    update_media_operation,
    update_media_operation_item,
)


def _create_media_operation(
    database_write_session,
    *,
    operation_idempotency_key="import-1",
    operation_caller_scope="workbench",
    preview_resource_id="preview-1",
    media_operation_kind="import",
    operation_request_digest="a" * 64,
    media_operation_status="queued",
    target_asset_id=None,
    operation_item_inputs=(),
):
    """Create a media operation of the requested kind for repository tests.

    Args:
        database_write_session: Caller-owned write session.
        operation_idempotency_key: Scoped idempotency key for the operation.
        operation_caller_scope: Calling scope that owns the operation.
        preview_resource_id: Preview identifier bound to the operation.
        media_operation_kind: Operation kind persisted on the row.
        operation_request_digest: Stable request digest for the operation.
        media_operation_status: Initial operation status.
        target_asset_id: Optional target asset identifier.
        operation_item_inputs: Ordered work-item inputs to persist.

    Returns:
        Newly inserted media-operation record.
    """
    return create_media_operation(
        database_write_session,
        MediaOperationInput(
            media_operation_kind=media_operation_kind,
            media_operation_caller_scope=operation_caller_scope,
            media_operation_idempotency_key=operation_idempotency_key,
            media_operation_request_digest=operation_request_digest,
            media_operation_status=media_operation_status,
            preview_resource_id=preview_resource_id,
            target_asset_id=target_asset_id,
            total_item_count=2,
        ),
        operation_item_inputs,
    )


def test_operation_identity_preview_and_items_are_durable(
    isolated_transaction_manager,
):
    """Persist operation identity, preview binding and ordered work items."""
    with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
        created_operation_record = _create_media_operation(
            operation_write_transaction.database_write_session,
            operation_item_inputs=(
                MediaOperationItemInput(
                    operation_item_index=0,
                    operation_unit_index=0,
                    operation_stage_name="queued",
                    operation_intent_record={"root_key": "temp/op/0"},
                ),
                MediaOperationItemInput(
                    operation_item_index=1,
                    operation_unit_index=0,
                    operation_stage_name="queued",
                    file_record_id=9,
                ),
            ),
        )
        media_operation_id = created_operation_record.media_operation_id
        assert created_operation_record.created_at_utc == created_operation_record.updated_at_utc

    with isolated_transaction_manager.open_read_session() as database_read_session:
        stored_operation_record = get_media_operation(database_read_session, media_operation_id)
        assert stored_operation_record.media_operation_idempotency_key == "import-1"
        assert find_media_operation(database_read_session, "import", "workbench", "import-1").media_operation_id == media_operation_id
        assert find_media_operation_by_preview(database_read_session, "workbench", "preview-1").media_operation_id == media_operation_id
        operation_item_page = list_media_operation_items(database_read_session, media_operation_id, maximum_item_count=1)
        assert len(operation_item_page.page_item_records) == 1
        assert operation_item_page.next_page_cursor == 0
        selected_item_record = operation_item_page.page_item_records[0]
        assert selected_item_record.media_operation_item_intent == {"root_key": "temp/op/0"}
        following_item_page = list_media_operation_items(
            database_read_session,
            media_operation_id,
            after_operation_item_index=operation_item_page.next_page_cursor,
        )
        assert [operation_item_record.operation_item_index for operation_item_record in following_item_page.page_item_records] == [1]
        assert following_item_page.next_page_cursor is None


def test_first_operation_item_returns_lowest_index_for_requested_operation(isolated_transaction_manager):
    """Select the first checkpoint even with gaps and other operations in the same session."""
    with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
        database_write_session = operation_write_transaction.database_write_session
        empty_operation_record = _create_media_operation(database_write_session)
        sparse_operation_record = _create_media_operation(
            database_write_session,
            operation_idempotency_key="sparse",
            preview_resource_id=None,
            operation_item_inputs=(MediaOperationItemInput(7, 0, "staged"), MediaOperationItemInput(3, 0, "queued")),
        )
        assert get_first_media_operation_item(database_write_session, empty_operation_record.media_operation_id) is None
        first_item_record = get_first_media_operation_item(database_write_session, sparse_operation_record.media_operation_id)
        assert first_item_record.operation_item_index == 3


def test_idempotency_is_scoped_by_kind_and_caller(isolated_transaction_manager):
    """Keep idempotency and preview identities distinct across kind and scope."""
    with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
        first_operation_record = _create_media_operation(operation_write_transaction.database_write_session)
        first_media_operation_id = first_operation_record.media_operation_id
        second_operation_record = _create_media_operation(
            operation_write_transaction.database_write_session,
            operation_caller_scope="agent",
        )
        second_media_operation_id = second_operation_record.media_operation_id
        third_operation_record = _create_media_operation(
            operation_write_transaction.database_write_session,
            media_operation_kind="export",
            operation_request_digest="b" * 64,
            preview_resource_id="preview-2",
        )
        third_media_operation_id = third_operation_record.media_operation_id
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert find_media_operation(database_read_session, "import", "workbench", "import-1").media_operation_id == first_media_operation_id
        assert find_media_operation(database_read_session, "import", "agent", "import-1").media_operation_id == second_media_operation_id
        assert find_media_operation(database_read_session, "export", "workbench", "import-1").media_operation_id == third_media_operation_id
        assert find_media_operation_by_preview(database_read_session, "agent", "preview-1").media_operation_id == second_media_operation_id


def test_unique_keys_and_preview_conflicts_are_database_constraints(
    isolated_transaction_manager,
):
    """Reject duplicate idempotency or preview identities at the database."""
    with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
        _create_media_operation(operation_write_transaction.database_write_session)
    with pytest.raises(IntegrityError):
        with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
            _create_media_operation(operation_write_transaction.database_write_session)
    with pytest.raises(IntegrityError):
        with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
            _create_media_operation(
                operation_write_transaction.database_write_session,
                operation_idempotency_key="different",
            )


def test_operation_updates_use_callers_transaction(
    isolated_transaction_manager,
):
    """Map external business keys while applying repository updates."""
    with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
        created_operation_record = _create_media_operation(
            operation_write_transaction.database_write_session,
            operation_item_inputs=(
                MediaOperationItemInput(
                    operation_item_index=0,
                    operation_unit_index=0,
                    operation_stage_name="queued",
                    operation_intent_record={"root_key": "temp/op/0"},
                ),
            ),
        )
        media_operation_id = created_operation_record.media_operation_id
        update_media_operation(
            operation_write_transaction.database_write_session,
            media_operation_id,
            {"status": "running", "phase": "copying", "processed": 1},
        )
        updated_item_record = update_media_operation_item(
            operation_write_transaction.database_write_session,
            media_operation_id,
            0,
            {
                "stage": "copying",
                "intent": {"bytes": 100},
                "result": {"bytes": 100},
            },
        )
        assert updated_item_record.media_operation_item_intent == {
            "root_key": "temp/op/0",
            "bytes": 100,
        }
        assert updated_item_record.operation_item_receipt == {"bytes": 100}
    with isolated_transaction_manager.open_read_session() as database_read_session:
        stored_operation_record = get_media_operation(database_read_session, media_operation_id)
        assert (
            stored_operation_record.media_operation_status,
            stored_operation_record.media_operation_phase,
            stored_operation_record.processed_item_count,
        ) == ("running", "copying", 1)
        stored_item_page = list_media_operation_items(database_read_session, media_operation_id)
        assert stored_item_page.page_item_records[0].media_operation_item_stage == "copying"


def test_operation_listing_views_counts_and_keyset_order(
    isolated_transaction_manager,
):
    """Filter operation views while preserving full counts and keyset order."""
    with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
        first_operation_record = _create_media_operation(
            operation_write_transaction.database_write_session,
            operation_idempotency_key="first",
            preview_resource_id="p1",
        )
        first_media_operation_id = first_operation_record.media_operation_id
        second_operation_record = _create_media_operation(
            operation_write_transaction.database_write_session,
            media_operation_kind="export",
            operation_caller_scope="agent",
            operation_idempotency_key="second",
            preview_resource_id="p2",
            operation_request_digest="b" * 64,
            media_operation_status="running",
        )
        second_media_operation_id = second_operation_record.media_operation_id
        update_media_operation(
            operation_write_transaction.database_write_session,
            first_media_operation_id,
            {"status": "failed"},
        )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        all_operations_page = list_media_operations(database_read_session, operation_view_kind="all", maximum_item_count=1)
        assert all_operations_page.matched_record_count == 2
        assert all_operations_page.active_operation_count == 1
        assert all_operations_page.page_item_records[0].media_operation_id == second_media_operation_id
        assert all_operations_page.next_page_cursor is not None
        last_operations_page = list_media_operations(
            database_read_session,
            operation_view_kind="all",
            after_operation_cursor=all_operations_page.next_page_cursor,
        )
        assert [listed_operation_record.media_operation_id for listed_operation_record in last_operations_page.page_item_records] == [
            first_media_operation_id
        ]
        active_operations_page = list_media_operations(database_read_session, operation_view_kind="active")
        assert [listed_operation_record.media_operation_id for listed_operation_record in active_operations_page.page_item_records] == [
            second_media_operation_id
        ]
        attention_operations_page = list_media_operations(database_read_session, operation_view_kind="attention")
        assert attention_operations_page.active_operation_count == 1
        assert [listed_operation_record.media_operation_id for listed_operation_record in attention_operations_page.page_item_records] == [
            first_media_operation_id
        ]
        import_attention_page = list_media_operations(database_read_session, media_operation_kind="import", operation_view_kind="attention")
        assert import_attention_page.matched_record_count == 1
        assert import_attention_page.active_operation_count == 0
        export_attention_page = list_media_operations(database_read_session, media_operation_kind="export", operation_view_kind="attention")
        assert export_attention_page.matched_record_count == 0
        assert export_attention_page.active_operation_count == 1


def test_active_operation_view_reuses_matched_count(isolated_transaction_manager, select_statement_recorder):
    """Execute one count for active view and two counts for all view."""
    with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
        _create_media_operation(operation_write_transaction.database_write_session)
    with isolated_transaction_manager.open_read_session() as database_read_session:
        recorded_select_statements = select_statement_recorder(database_read_session)
        active_operations_page = list_media_operations(database_read_session, operation_view_kind="active")
        active_count_statements = [
            executed_sql_statement for executed_sql_statement in recorded_select_statements if "count(" in executed_sql_statement.casefold()
        ]
        assert active_operations_page.active_operation_count == active_operations_page.matched_record_count == 1
        assert len(active_count_statements) == 1
        recorded_select_statements.clear()
        all_operations_page = list_media_operations(database_read_session, operation_view_kind="all")
        all_count_statements = [
            executed_sql_statement for executed_sql_statement in recorded_select_statements if "count(" in executed_sql_statement.casefold()
        ]
        assert all_operations_page.active_operation_count == 1
        assert len(all_count_statements) == 2


def test_operation_item_deletion_cascades_and_asset_identity_has_no_foreign_key(
    isolated_transaction_manager,
):
    """Cascade item deletion while keeping asset identity outside foreign keys."""
    with isolated_transaction_manager.open_write_transaction() as operation_write_transaction:
        created_operation_record = _create_media_operation(
            operation_write_transaction.database_write_session,
            media_operation_kind="delete",
            operation_idempotency_key="delete-1",
            operation_request_digest="c" * 64,
            preview_resource_id=None,
            target_asset_id=123,
            operation_item_inputs=(
                MediaOperationItemInput(
                    operation_item_index=0,
                    operation_unit_index=0,
                    operation_stage_name="queued",
                    asset_record_id=123,
                    file_record_id=456,
                ),
            ),
        )
        media_operation_id = created_operation_record.media_operation_id
        operation_write_transaction.database_write_session.delete(created_operation_record)
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert get_media_operation(database_read_session, media_operation_id) is None
        assert database_read_session.get(MediaOperationItemRecord, (media_operation_id, 0)) is None
    assert "media_asset_id" not in {table_foreign_key.parent.name for table_foreign_key in MediaOperationRecord.__table__.foreign_keys}
