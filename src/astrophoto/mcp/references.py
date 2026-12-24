"""Short wire references for top-level MCP fields. Services still verify the original values."""

from collections import OrderedDict
from contextvars import ContextVar
from secrets import randbelow
from threading import Lock
from typing import Any

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError

MAX_MCP_REFERENCES = 8192
session_scope: ContextVar[str | None] = ContextVar("mcp_session", default=None)
_INPUT = ("preview_id", "destination", "confirmation", "after")
_OUTPUT = ("preview_id", "destination", "confirmation", "next_cursor")


def reference_schema(schema: dict[str, Any], *, output: bool, raw_fields: frozenset[str] = frozenset()) -> dict[str, Any]:
    # RootModel unions (repair and operation receipts) place their variants in $defs.
    for model in (schema, *schema.get("$defs", {}).values()):
        fields = model.get("properties", {})
        for name in _OUTPUT if output else _INPUT:
            if name not in fields or name in raw_fields:
                continue
            old = fields[name]
            number = {"type": "integer", "minimum": 1}
            if {"type": "null"} in old.get("anyOf", []):
                fields[name] = {"anyOf": [number, {"type": "null"}]}
                if "default" in old:
                    fields[name]["default"] = old["default"]
            else:
                fields[name] = number
    return schema


class References:
    def __init__(self) -> None:
        self._lock = Lock()
        self._values: OrderedDict[int, tuple[str | None, str | None, str, str]] = OrderedDict()
        self._keys: dict[tuple[str | None, str | None, str, str], int] = {}

    def encode(self, data: dict[str, object], instance: str | None) -> dict[str, object]:
        for field in _OUTPUT:
            value = data.get(field)
            if not isinstance(value, str):
                continue
            entry = (session_scope.get(), instance, field, value)
            with self._lock:
                key = self._keys.get(entry)
                if key is None:
                    key = 1 + randbelow(99_999_999)
                    while key in self._values:
                        key = 1 + randbelow(99_999_999)
                    if len(self._values) >= MAX_MCP_REFERENCES:
                        _, expired = self._values.popitem(last=False)
                        del self._keys[expired]
                    self._keys[entry] = key
                    self._values[key] = entry
                self._values.move_to_end(key)
                data[field] = key
        return data

    def decode(self, arguments: dict[str, object], instance: str | None, *, raw_fields: frozenset[str] = frozenset()) -> dict[str, object]:
        """Decode and validate a tool reference before using it."""
        result = arguments.copy()
        for field in _INPUT:
            key = arguments.get(field)
            if key is None or field in raw_fields:
                continue
            kind = "next_cursor" if field == "after" else field
            if type(key) is int:
                with self._lock:
                    entry = self._values.get(key)
                    if entry and entry[:3] == (session_scope.get(), instance, kind):
                        self._values.move_to_end(key)
                        result[field] = entry[3]
                        continue
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"field": field, "validation_type": "invalid_reference"})
        return result
