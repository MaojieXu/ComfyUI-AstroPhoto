"""Shared allowlist for public lookup keys, never arbitrary application details."""

import re
from collections.abc import Mapping

PUBLIC_TOKEN = re.compile(r"[a-zA-Z0-9_-]{1,128}")


def public_reference(details: Mapping[str, object]) -> dict[str, object]:
    public = {}
    for key in ("operation_id", "record_id", "resource_id"):
        value = details.get(key)
        if type(value) is int or (isinstance(value, str) and PUBLIC_TOKEN.fullmatch(value)):
            public[key] = value
    return public
