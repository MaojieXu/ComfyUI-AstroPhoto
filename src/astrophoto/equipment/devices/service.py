"""Transactional device operations, including release of live references."""

from ...core.errors import FailureEvidence, StorageError
from ...assets.catalog import writes as catalog_writes
from ...assets.library import writes as library_writes
from ..rules import invalid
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
