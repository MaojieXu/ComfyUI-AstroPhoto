"""Transactional device operations, including release of live references."""

from ...assets.catalog import writes as catalog_writes
from ...assets.library import writes as library_writes
from ..queries import columns
from ..rules import invalid
from ..trains import queries as train_queries, writes as train_writes
from . import queries, writes
from .schemas import CreateDevice, PatchDevice


def detail(session, device):
    usage = [{"train_id": train.id, "name": train.name}
             for train in train_queries.using_device(session, device.id)]
    return {**columns(device), "usage_summary": usage}


class EquipmentService:
    def __init__(self, db):
        self.db = db

    def list_equipment(self, *, kind=None, q="", archived="false", after=None, limit=50, sort=None, exact_name=None):
        with self.db.session(transaction="read") as session:
            return queries.list_devices(session, kind=kind, q=q, archived=archived, after=after, limit=limit,
                                        sort=sort, exact_name=exact_name)

    def get_equipment(self, equipment_id):
        with self.db.session(transaction="read") as session:
            return detail(session, queries.require(session, equipment_id))

    def create_equipment(self, body: CreateDevice):
        with self.db.session(transaction="write") as session:
            if queries.name_taken(session, body.name):
                invalid("name", "duplicate")
            return detail(session, writes.create(session, body))

    def update_equipment(self, equipment_id, body: PatchDevice):
        with self.db.session(transaction="write") as session:
            device = queries.require(session, equipment_id)
            if "name" in body.model_fields_set and queries.name_taken(session, body.name, excluding=device.id):
                invalid("name", "duplicate")
            writes.patch(session, device, body)
            return detail(session, device)

    def set_archived(self, equipment_id, archived):
        with self.db.session(transaction="write") as session:
            device = queries.require(session, equipment_id)
            writes.set_archived(session, device, archived)
            return detail(session, device)

    def delete_equipment(self, equipment_id):
        with self.db.session(transaction="write") as session:
            device = queries.require(session, equipment_id)
            for train in train_queries.using_device(session, equipment_id):
                train_writes.detach_device(session, train, equipment_id)
            catalog_writes.detach_equipment(session, equipment_id)
            library_writes.detach_equipment(session, equipment_id)
            writes.remove(session, device)
