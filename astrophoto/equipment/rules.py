"""Name identity and field-level business errors shared by optical records."""

from unicodedata import normalize

from ..core.errors import StorageError


def name_key(name):
    return normalize("NFC", name.strip().casefold())


def invalid(field, reason="invalid_value", code="EQUIPMENT_VALIDATION_FAILED"):
    raise StorageError(code, details={"fields": {field: reason}})


def update_result(before, after, fields):
    changed = [field for field, old, new in fields if old != new]
    cleared = [field for field, old, new in fields if old != new and (new is None or new == [])]
    return {"before": before, "after": after, "changed": changed, "cleared": cleared}
