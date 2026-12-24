"""Authenticated continuations and short-lived deletion confirmations for one storage binding."""

import base64
import hmac
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from time import monotonic_ns
from typing import Literal, NamedTuple

from pydantic import MISSING, TypeAdapter

from ...core.constants import DELETE_CONFIRMATION_TTL_SECONDS
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.repositories.equipment.queries import EquipmentPageCursor
from ...domain.equipment import name_key
from ...schemas.common import ResourceId
from ...schemas.equipment import EquipmentListInput
from ...schemas.equipment_common import EquipmentUsageInput, ListInput, PageInput

# Covers a case-folded 128-character name, integer ID, encoding and signature.
MAX_EQUIPMENT_TOKEN_LENGTH = 4096


class DeletionScope(NamedTuple):
    """Rebuild from current facts in the write transaction, never from client claims."""

    resource: Literal["equipment", "equipment_setups"]
    resource_id: int
    row_version: int
    # IDs of owned links in stable order. Member status does not change deletion scope.
    member_ids: tuple[int, ...] = ()


_PAGE = TypeAdapter(tuple[str, ResourceId])
_USAGE = TypeAdapter(ResourceId | tuple[Literal["asset"], ResourceId])


def _list_scope(query: ListInput) -> tuple[str, ...]:
    if isinstance(query, EquipmentListInput):
        resource = "equipment"
        kind = "" if query.type is MISSING else query.type
    else:
        resource, kind = "equipment_setups", ""
    return (
        resource,
        kind,
        name_key(query.q),
        "" if query.exact_name is MISSING else name_key(query.exact_name),
        query.status,
        query.sort,
        query.direction,
    )


def _usage_scope(target_id: int, query: PageInput) -> tuple[int, str]:
    if not isinstance(query, EquipmentUsageInput):
        return target_id, "setup_assets"
    return target_id, "" if query.relation is MISSING else query.relation


@dataclass(frozen=True, slots=True)
class EquipmentTokens:
    runtime_id: str
    instance_id: str
    _key: bytes = field(default_factory=lambda: secrets.token_bytes(32), repr=False)
    clock: Callable[[], int] = field(default=monotonic_ns, repr=False)

    def _signature(self, purpose: str, scope: tuple, payload: str) -> str:
        # Scope is authenticated but never copied into the public token.
        message = json.dumps((purpose, self.runtime_id, self.instance_id, scope, payload), separators=(",", ":"))
        return hmac.digest(self._key, message.encode("ascii"), "sha256").hex()

    def _sign(self, purpose: str, scope: tuple, payload: str) -> str:
        return f"{payload}.{self._signature(purpose, scope, payload)}"

    def _verify(self, purpose: str, scope: tuple, token: str) -> str:
        if len(token) > MAX_EQUIPMENT_TOKEN_LENGTH or not token.isascii():
            raise ValueError("Invalid token")
        payload, _, signature = token.partition(".")
        if not hmac.compare_digest(signature, self._signature(purpose, scope, payload)):
            raise ValueError("Invalid signature")
        return payload

    def _cursor(self, purpose: str, scope: tuple, key: EquipmentPageCursor | int | None) -> str | None:
        if key is None:
            return None
        payload = base64.urlsafe_b64encode(json.dumps(key, ensure_ascii=False).encode()).decode("ascii")
        return self._sign(purpose, scope, payload)

    def _read_cursor[T](self, purpose: str, scope: tuple, token: str, adapter: TypeAdapter[T]) -> T:
        try:
            payload = self._verify(purpose, scope, token)
            return adapter.validate_json(base64.b64decode(payload, altchars=b"-_", validate=True), strict=True)
        except ValueError:
            raise AstroPhotoError(
                ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED, details={"fields": {"after": "invalid_cursor"}}
            ) from None

    def list_cursor(self, query: ListInput, key: EquipmentPageCursor | None) -> str | None:
        return self._cursor("list", _list_scope(query), key)

    def list_key(self, query: ListInput) -> EquipmentPageCursor | None:
        if query.after is MISSING:
            return None
        return self._read_cursor("list", _list_scope(query), query.after, _PAGE)

    def usage_cursor(self, target_id: int, query: PageInput, key: int | tuple[Literal["asset"], int] | None) -> str | None:
        return self._cursor("usage", _usage_scope(target_id, query), key)

    def usage_key(self, target_id: int, query: PageInput) -> int | tuple[Literal["asset"], int] | None:
        if query.after is MISSING:
            return None
        return self._read_cursor("usage", _usage_scope(target_id, query), query.after, _USAGE)

    def confirmation(self, scope: DeletionScope) -> str:
        expiry = self.clock() + DELETE_CONFIRMATION_TTL_SECONDS * 1_000_000_000
        return self._sign("delete", scope, str(expiry))

    def verify_confirmation(self, scope: DeletionScope, token: str) -> None:
        try:
            expiry = int(self._verify("delete", scope, token))
            if expiry <= self.clock():
                raise ValueError("Expired confirmation")
        except ValueError:
            raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, details={"reason": "confirmation_invalid"}) from None
