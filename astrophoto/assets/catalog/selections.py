"""Resolve named catalog references in the transaction that consumes them."""

from ...core.errors import StorageError
from ...equipment.devices import queries as devices
from ...equipment.trains import queries as trains
from .queries import collection_by_name


def _resolve(fields, session, name_field, id_field, lookup):
    if name_field not in fields:
        return
    if id_field in fields:
        raise StorageError("INVALID_REQUEST", details={"field": name_field, "reason": "duplicate_selector"})
    name = fields.pop(name_field)
    row = lookup(session, name) if name is not None else None
    if name is not None and row is None:
        raise StorageError("LIBRARY_RECORD_NOT_FOUND", details={"name": name})
    fields[id_field] = row.id if row is not None else None


def resolve(session, fields):
    """Accept names or IDs and preserve explicit clearing for partial changes."""
    values = dict(fields)
    uses_filter_name = "filter_name" in values
    _resolve(values, session, "equipment_group", "equipment_train_id", trains.by_name)
    _resolve(values, session, "filter_name", "filter_id", devices.by_name)
    _resolve(values, session, "source_collection_name", "source_collection_id", collection_by_name)
    if uses_filter_name:
        values.setdefault("filter_state", "selected" if values["filter_id"] is not None else "unknown")
    if values.get("filter_state") in {"none", "unknown"}:
        values.setdefault("filter_id", None)
    return values
