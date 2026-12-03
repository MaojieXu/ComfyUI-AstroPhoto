"""Name identity and field-level business errors shared by optical records."""

from unicodedata import normalize

from ..core.errors import StorageError


def name_key(name):
    return normalize("NFC", name.strip().casefold())


def invalid(field, reason="invalid_value", code="EQUIPMENT_VALIDATION_FAILED"):
    raise StorageError(code, details={"fields": {field: reason}})
