"""Transactional optical train operations."""

from ...core.errors import FailureEvidence, StorageError
from ..rules import invalid
from ..snapshots import ROLES, validate_train_components
from . import queries, selections, writes
from .schemas import CreateTrain


class OpticalTrainService:
    def __init__(self, db):
        self.db = db

    def list_trains(self, *, q="", after=None, limit=50, sort=None, exact_name=None):
        with self.db.session(transaction="read") as session:
            return queries.list_trains(session, q=q, after=after, limit=limit,
                                       sort=sort, exact_name=exact_name)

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

    def delete_train(self, train_id, token):
        with self.db.session(transaction="write") as session:
            train = queries.require(session, train_id)
            from .. import impact
            impact.verify(impact.train(session, train), token)
            writes.remove(session, train)

    def deletion_impact(self, train_id):
        with self.db.session(transaction="read") as session:
            from .. import impact
            return impact.train(session, queries.require(session, train_id))

    @staticmethod
    def _by_name(session, name):
        train = queries.by_name(session, name)
        if train is None:
            raise StorageError("TRAIN_NOT_FOUND",
                               diagnostic=FailureEvidence("resolve_train_name", "lookup_missing"))
        return train

    def resolve_name(self, name):
        with self.db.session(transaction="read") as session:
            return queries.describe(session, self._by_name(session, name), detail=True)
