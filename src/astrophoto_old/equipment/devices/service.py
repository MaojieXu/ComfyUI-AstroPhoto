"""Transactional device operations, including release of live references."""

from ...core.errors import FailureEvidence, StorageError
from ...assets.catalog import writes as catalog_writes
from ...assets.library import writes as library_writes
from ..rules import invalid, update_result
from ..trains import queries as train_queries, writes as train_writes
from . import queries, writes
from .schemas import CreateDevice


def detail(session, device):
    usage = [{"train_id": train.id, "name": train.name}
             for train in train_queries.using_device(session, device.id)]
    return {**queries.public_record(device), "usage_summary": usage}


class EquipmentService:
    def __init__(self, db):
        self.db = db

    def list_equipment(self, *, kind=None, q="", after=None, limit=50, sort=None, exact_name=None):
        with self.db.session(transaction="read") as session:
            return queries.list_devices(session, kind=kind, q=q, after=after, limit=limit,
                                        sort=sort, exact_name=exact_name)

    def get_equipment(self, equipment_id):
        with self.db.session(transaction="read") as session:
            return detail(session, queries.require(session, equipment_id))

    def create_equipment(self, body: CreateDevice):
        with self.db.session(transaction="write") as session:
            if queries.name_taken(session, body.name):
                invalid("name", "duplicate", diagnostic=FailureEvidence("create_equipment", "duplicate_resource"))
            return detail(session, writes.create(session, body))

    def update(self, key, changes):
        """Update an active record selected by ID."""
        with self.db.session(transaction="write") as session:
            return self._update(session, queries.require(session, key), changes)

    def update_by_name(self, request):
        """Resolve the name and apply the patch in the same transaction."""
        with self.db.session(transaction="write") as session:
            return self._update(session, self._by_name(session, request.name), request.changes)

    @staticmethod
    def _update(session, row, changes):
        before = detail(session, row)
        patch = changes.model_dump(exclude_unset=True)
        if patch.pop("expected_version", row.row_version) != row.row_version:
            raise StorageError("REVISION_CONFLICT", diagnostic=FailureEvidence("update_device", "revision_mismatch"))
        if "name" in patch and queries.name_taken(session, patch["name"], excluding=row.id):
            invalid("name", "duplicate", diagnostic=FailureEvidence("update_device", "duplicate_resource"))
        values = {field: value for field, value in patch.items() if getattr(row, field) != value}
        if values:
            writes.update(session, row, values)
        after = detail(session, row)
        return update_result(before, after, [(key, before.get(key), after.get(key)) for key in values])

    def delete_equipment(self, equipment_id, token):
        with self.db.session(transaction="write") as session:
            from .. import impact
            device = queries.require(session, equipment_id)
            receipt = impact.device(session, device)
            impact.verify(receipt, token)
            for train in train_queries.using_device(session, equipment_id):
                train_writes.detach_device(session, train, equipment_id)
            catalog_writes.detach_equipment(session, equipment_id)
            library_writes.detach_equipment(session, equipment_id)
            writes.remove(session, device)

    def deletion_impact(self, equipment_id):
        with self.db.session(transaction="read") as session:
            from .. import impact
            return impact.device(session, queries.require(session, equipment_id))

    @staticmethod
    def _by_name(session, name):
        device = queries.by_name(session, name)
        if device is None:
            raise StorageError("EQUIPMENT_NOT_FOUND",
                               diagnostic=FailureEvidence("resolve_device_name", "lookup_missing"))
        return device

    def resolve_name(self, name):
        with self.db.session(transaction="read") as session:
            return detail(session, self._by_name(session, name))
