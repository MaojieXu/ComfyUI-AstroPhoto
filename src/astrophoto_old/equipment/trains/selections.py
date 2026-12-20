"""Resolve exact member names to IDs within the train write transaction."""

from ...core.errors import FailureEvidence
from ..devices.queries import by_names
from ..rules import invalid, name_key

NAME_FIELDS = {
    "camera_name": "camera_id",
    "primary_optics_name": "primary_optics_id",
    "accessory_name": "accessory_id",
    "filter_names": "filter_ids",
    "other_names": "other_ids",
}


def resolve(session, submitted):
    values = dict(submitted)
    selections = {}
    for field, target in NAME_FIELDS.items():
        if field not in values:
            continue
        if target in values:
            invalid(field, "duplicate_selector",
                    diagnostic=FailureEvidence("resolve_train_members", "duplicate_resource"))
        supplied = values.pop(field)
        names = supplied if isinstance(supplied, list) else [] if supplied is None else [supplied]
        keys = [name_key(name) for name in names]
        if len(set(keys)) != len(keys):
            invalid(field, "duplicate", diagnostic=FailureEvidence("resolve_train_members", "duplicate_resource"))
        selections[field] = keys
    matches = by_names(session, (key for keys in selections.values() for key in keys))
    for field, keys in selections.items():
        if any(key not in matches for key in keys):
            invalid(field, "missing_equipment", diagnostic=FailureEvidence("resolve_train_members", "lookup_missing"))
        ids = [matches[key].id for key in keys]
        target = NAME_FIELDS[field]
        values[target] = ids if target.endswith("_ids") else next(iter(ids), None)
    return values
