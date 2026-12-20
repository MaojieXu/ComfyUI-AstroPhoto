import pytest
from sqlalchemy.exc import IntegrityError

from astrophoto_new.database.models import AssetOperation, AssetOperationItem
from astrophoto_new.database.repositories.assets.operations import (
    OperationCreate,
    OperationItemCreate,
    create_operation,
    find_operation,
    find_operation_by_preview,
    get_operation,
    list_operation_items,
    list_operations,
    request_cancel,
    update_operation,
    update_operation_item,
)


def _create(session, *, key="import-1", scope="workbench", preview="preview-1", items=()):
    return create_operation(
        session,
        OperationCreate(
            kind="import",
            caller_scope=scope,
            idempotency_key=key,
            request_digest="a" * 64,
            preview_id=preview,
            total=2,
        ),
        items,
    )


def test_operation_identity_preview_and_items_are_durable(database):
    with database.write() as tx:
        operation = _create(
            tx.session,
            items=(
                OperationItemCreate(item_index=0, unit_index=0, stage="queued", intent={"root_key": "temp/op/0"}),
                OperationItemCreate(item_index=1, unit_index=0, stage="queued", file_id=9),
            ),
        )
        operation_id = operation.id
        assert operation.created_at_utc == operation.updated_at_utc

    with database.read() as session:
        assert get_operation(session, operation_id).idempotency_key == "import-1"
        assert find_operation(session, "import", "workbench", "import-1").id == operation_id
        assert find_operation_by_preview(session, "workbench", "preview-1").id == operation_id
        page = list_operation_items(session, operation_id, limit=1)
        assert len(page.items) == 1 and page.next_key == 0
        assert page.items[0].intent == {"root_key": "temp/op/0"}
        next_page = list_operation_items(session, operation_id, after=page.next_key)
        assert [item.item_index for item in next_page.items] == [1]
        assert next_page.next_key is None


def test_idempotency_is_scoped_by_kind_and_caller(database):
    with database.write() as tx:
        first = _create(tx.session)
        first_id = first.id
        second = _create(tx.session, scope="agent", preview="preview-1")
        second_id = second.id
        third = create_operation(
            tx.session,
            OperationCreate(kind="export", caller_scope="workbench", idempotency_key="import-1", request_digest="b" * 64),
        )
        third_id = third.id
    with database.read() as session:
        assert find_operation(session, "import", "workbench", "import-1").id == first_id
        assert find_operation(session, "import", "agent", "import-1").id == second_id
        assert find_operation(session, "export", "workbench", "import-1").id == third_id
        assert find_operation_by_preview(session, "agent", "preview-1").id == second_id


def test_unique_keys_and_preview_conflicts_are_database_constraints(database):
    with database.write() as tx:
        _create(tx.session)
    with pytest.raises(IntegrityError):
        with database.write() as tx:
            _create(tx.session)
    with pytest.raises(IntegrityError):
        with database.write() as tx:
            _create(tx.session, key="different", preview="preview-1")


def test_operation_updates_and_cancel_request_use_callers_transaction(database):
    with database.write() as tx:
        operation = _create(tx.session, items=(OperationItemCreate(item_index=0, unit_index=0, stage="queued"),))
        operation_id = operation.id
        update_operation(tx.session, operation_id, {"status": "running", "phase": "copying", "processed": 1})
        item = update_operation_item(tx.session, operation_id, 0, {"stage": "copying", "result": {"bytes": 100}})
        assert item.result == {"bytes": 100}
        assert request_cancel(tx.session, operation_id).cancel_requested
    with database.read() as session:
        operation = get_operation(session, operation_id)
        assert (operation.status, operation.phase, operation.processed, operation.cancel_requested) == ("running", "copying", 1, True)
        assert list_operation_items(session, operation_id).items[0].stage == "copying"


def test_operation_listing_views_counts_and_keyset_order(database):
    with database.write() as tx:
        first = _create(tx.session, key="first", preview="p1")
        first_id = first.id
        second = create_operation(
            tx.session,
            OperationCreate(kind="export", caller_scope="agent", idempotency_key="second", request_digest="b" * 64, status="running"),
        )
        second_id = second.id
        update_operation(tx.session, first_id, {"status": "failed"})
    with database.read() as session:
        all_items = list_operations(session, view="all", limit=1)
        assert all_items.total == 2 and all_items.active_count == 1
        assert all_items.items[0].id == second_id and all_items.next_key is not None
        last = list_operations(session, view="all", after=all_items.next_key)
        assert [item.id for item in last.items] == [first_id]
        assert [item.id for item in list_operations(session, view="active").items] == [second_id]
        assert [item.id for item in list_operations(session, view="attention").items] == [first_id]


def test_operation_item_foreign_key_cascades_and_asset_identity_is_not_a_foreign_key(database):
    with database.write() as tx:
        operation = create_operation(
            tx.session,
            OperationCreate(
                kind="delete", caller_scope="workbench", idempotency_key="delete-1", request_digest="c" * 64, target_asset_id=123
            ),
            (OperationItemCreate(item_index=0, unit_index=0, stage="queued", asset_id=123, file_id=456),),
        )
        operation_id = operation.id
        tx.session.delete(operation)
    with database.read() as session:
        assert get_operation(session, operation_id) is None
        assert session.get(AssetOperationItem, (operation_id, 0)) is None
    assert "asset_id" not in {fk.parent.name for fk in AssetOperation.__table__.foreign_keys}
