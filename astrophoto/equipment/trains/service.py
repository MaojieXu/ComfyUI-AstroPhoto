"""Transactional optical train operations."""

from ...core.errors import FailureEvidence, StorageError
from ..rules import invalid, update_result
from ..snapshots import ROLES, train_members, validate_train_components
from . import queries, selections, writes
from .schemas import CreateTrain, PatchTrain


class OpticalTrainService:
    def __init__(self, db):
        self.db = db

    def list_trains(self, *, q="", archived="false", after=None, limit=50, status=None, sort=None, exact_name=None):
        with self.db.session(transaction="read") as session:
            return queries.list_trains(session, q=q, archived=archived, after=after, limit=limit,
                                       status=status, sort=sort, exact_name=exact_name)

    def get_train(self, train_id):
        with self.db.session(transaction="read") as session:
            return queries.describe(session, queries.require(session, train_id), detail=True)

    def create_train(self, body: CreateTrain):
        with self.db.session(transaction="write") as session:
            if queries.name_taken(session, body.name):
                invalid("name", "duplicate", diagnostic=FailureEvidence("create_train", "duplicate_resource"))
            changes = selections.resolve(session, body.model_dump(exclude_unset=True))
            values = {**{role: [] if role.endswith("_ids") else None for role in ROLES}, **changes}
            validate_train_components(session, values)
            train = writes.create(session, values)
            return queries.describe(session, train, detail=True)

    def update_train(self, train_id, body: PatchTrain):
        with self.db.session(transaction="write") as session:
            train = queries.require(session, train_id)
            if train.deleted_at_utc:
                raise StorageError("TRAIN_NOT_FOUND",
                                   diagnostic=FailureEvidence("apply_train_change", "state_conflict"))
            if train.archived_at_utc:
                raise StorageError("TRAIN_ARCHIVED",
                                   diagnostic=FailureEvidence("apply_train_change", "state_conflict"))
            train_members(session, train)
            changes = selections.resolve(session, body.model_dump(exclude_unset=True))
            previous = {role: getattr(train, role) for role in ROLES}
            validate_train_components(session, {**previous, **changes}, previous)
            if "name" in changes and queries.name_taken(session, body.name, excluding=train.id):
                invalid("name", "duplicate", diagnostic=FailureEvidence("update_train", "duplicate_resource"))
            writes.patch(session, train, changes)
            return queries.describe(session, train, detail=True)

    def delete_train(self, train_id, token):
        with self.db.session(transaction="write") as session:
            train = queries.require(session, train_id)
            if train.deleted_at_utc:
                raise StorageError("TRAIN_NOT_FOUND",
                                   diagnostic=FailureEvidence("delete_train", "state_conflict"))
            from .. import impact
            impact.verify(impact.train(session, train), token)
            writes.remove(session, train)

    def set_archived(self, train_id, archived):
        with self.db.session(transaction="write") as session:
            train = queries.require(session, train_id)
            if train.deleted_at_utc:
                raise StorageError("TRAIN_NOT_FOUND",
                                   diagnostic=FailureEvidence("apply_train_change", "state_conflict"))
            writes.set_archived(session, train, archived)
            return queries.describe(session, train, detail=True)

    def deletion_impact(self, train_id):
        with self.db.session(transaction="read") as session:
            from .. import impact
            return impact.train(session, queries.require(session, train_id))

    @staticmethod
    def _by_name(session, name, include_archived):
        train = queries.by_name(session, name)
        if train is None or (train.archived_at_utc and not include_archived):
            raise StorageError("TRAIN_NOT_FOUND",
                               diagnostic=FailureEvidence("resolve_train_name", "lookup_missing"))
        return train

    def resolve_name(self, name, include_archived=False):
        with self.db.session(transaction="read") as session:
            return queries.describe(session, self._by_name(session, name, include_archived), detail=True)

    def update_by_name(self, name, body):
        with self.db.session(transaction="write") as session:
            train = self._by_name(session, name, False)
            before = queries.describe(session, train, detail=True)
            changes = selections.resolve(session, body.model_dump(exclude_unset=True))
            previous = {role: getattr(train, role) for role in ROLES}
            validate_train_components(session, {**previous, **changes}, previous)
            if "name" in changes and queries.name_taken(session, body.name, excluding=train.id):
                invalid("name", "duplicate", diagnostic=FailureEvidence("update_train", "duplicate_resource"))
            writes.patch(session, train, changes)
            after = queries.describe(session, train, detail=True)
            def visible(item):
                summary = item["summary"]
                return {"name": item["name"], "notes": item["notes"], "camera": summary["camera"],
                        "primary_optics": summary["primary_optics"],
                        "accessory": next(iter(summary["accessories"]), None),
                        "filters": summary["filters"], "other": summary["others"]}
            old, new = visible(before), visible(after)
            return update_result(before, after, [(key, old[key], new[key]) for key in old])

    def archive_by_name(self, name, archived):
        with self.db.session(transaction="write") as session:
            train = self._by_name(session, name, True)
            writes.set_archived(session, train, archived)
            return queries.describe(session, train, detail=True)
