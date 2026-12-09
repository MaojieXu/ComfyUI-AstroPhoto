"""Transactional device operations, including release of live references."""

from ...core.errors import FailureEvidence, StorageError
from ...assets.catalog import writes as catalog_writes
from ...assets.library import writes as library_writes
from ..queries import columns
from ..rules import invalid, update_result
from ..trains import queries as train_queries, writes as train_writes
from . import presets, queries, writes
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
                invalid("name", "duplicate", diagnostic=FailureEvidence("create_equipment", "duplicate_resource"))
            return detail(session, writes.create(session, body))

    def update_equipment(self, equipment_id, body: PatchDevice):
        with self.db.session(transaction="write") as session:
            device = queries.require(session, equipment_id)
            if "name" in body.model_fields_set and queries.name_taken(session, body.name, excluding=device.id):
                invalid("name", "duplicate", diagnostic=FailureEvidence("update_equipment", "duplicate_resource"))
            writes.patch(session, device, body)
            return detail(session, device)

    def set_archived(self, equipment_id, archived):
        with self.db.session(transaction="write") as session:
            device = queries.require(session, equipment_id)
            writes.set_archived(session, device, archived)
            return detail(session, device)

    def delete_equipment(self, equipment_id, token):
        with self.db.session(transaction="write") as session:
            from .. import impact
            device = queries.require(session, equipment_id)
            impact.verify(impact.device(session, device), token)
            for train in train_queries.using_device(session, equipment_id, include_deleted=True):
                train_writes.detach_device(session, train, equipment_id)
            catalog_writes.detach_equipment(session, equipment_id)
            library_writes.detach_equipment(session, equipment_id)
            writes.remove(session, device)

    def list_presets(self, camera_id):
        with self.db.session(transaction="read") as session:
            return {"items": [columns(item) for item in presets.list_presets(session, camera_id)]}

    def create_preset(self, camera_id, body):
        with self.db.session(transaction="write") as session:
            item, created = presets.collect(session, camera_id, body.model_dump())
            return {"preset": columns(item), "created": created}

    def delete_preset(self, camera_id, preset_id, token):
        with self.db.session(transaction="write") as session:
            from .. import impact
            impact.verify(impact.preset(session, camera_id, preset_id), token)
            presets.remove(session, camera_id, preset_id)

    def deletion_impact(self, equipment_id):
        with self.db.session(transaction="read") as session:
            from .. import impact
            return impact.device(session, queries.require(session, equipment_id))

    def preset_deletion_impact(self, camera_id, preset_id):
        with self.db.session(transaction="read") as session:
            from .. import impact
            return impact.preset(session, camera_id, preset_id)

    @staticmethod
    def _by_name(session, name, include_archived):
        device = queries.by_name(session, name)
        if device is None or (device.archived_at_utc and not include_archived):
            raise StorageError("EQUIPMENT_NOT_FOUND",
                               diagnostic=FailureEvidence("resolve_device_name", "lookup_missing"))
        return device

    def resolve_name(self, name, include_archived=False):
        with self.db.session(transaction="read") as session:
            return detail(session, self._by_name(session, name, include_archived))

    def update_by_name(self, name, body):
        with self.db.session(transaction="write") as session:
            device = self._by_name(session, name, False)
            before = detail(session, device)
            if "name" in body.model_fields_set and queries.name_taken(session, body.name, excluding=device.id):
                invalid("name", "duplicate", diagnostic=FailureEvidence("update_equipment", "duplicate_resource"))
            writes.patch(session, device, body)
            after = detail(session, device)
            return update_result(before, after, [(key, before[key], after[key]) for key in body.model_dump(exclude_unset=True)])

    def archive_by_name(self, name, archived):
        with self.db.session(transaction="write") as session:
            device = self._by_name(session, name, True)
            writes.set_archived(session, device, archived)
            return detail(session, device)
