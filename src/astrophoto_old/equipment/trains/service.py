"""Transactional optical train operations."""

from ...core.errors import FailureEvidence, StorageError
from ..rules import invalid, update_result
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
        before = queries.describe(session, row, detail=True)
        patch = selections.resolve(session, changes.model_dump(exclude_unset=True))
        if patch.pop("expected_version", row.row_version) != row.row_version:
            raise StorageError("REVISION_CONFLICT", diagnostic=FailureEvidence("update_group", "revision_mismatch"))
        if "name" in patch and queries.name_taken(session, patch["name"], excluding=row.id):
            invalid("name", "duplicate", diagnostic=FailureEvidence("update_group", "duplicate_resource"))
        values = {field: value for field, value in patch.items() if getattr(row, field) != value}
        if before["has_capture_references"] and values.keys() & {"camera_id", "primary_optics_id", "accessory_id"}:
            raise StorageError("REVISION_CONFLICT", details={"reason": "save_as_required"},
                               diagnostic=FailureEvidence("update_group", "state_conflict"))
        validate_train_components(session, {role: values.get(role, getattr(row, role)) for role in ROLES})
        if values:
            writes.update(session, row, values)
        after = queries.describe(session, row, detail=True)
        return update_result(before, after, [(key, before.get(key), after.get(key)) for key in values])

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
