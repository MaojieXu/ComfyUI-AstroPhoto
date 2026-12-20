"""Instance-bound keyset cursors for Asset queries."""

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass, field
from time import monotonic_ns

from pydantic import MISSING

from ...core.config.equipment import DELETE_CONFIRMATION_TTL_SECONDS
from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...database.repositories.assets.types import AssetPageKey
from ...schemas.assets import AssetFilters, AssetQuery, OpaqueToken
from ...schemas.projects import ProjectQuery


@dataclass(frozen=True, slots=True)
class AssetTokens:
    runtime_id: str
    instance_id: str
    _key: bytes = field(default_factory=lambda: secrets.token_bytes(32), repr=False)

    def _scope(self, purpose: str, query: AssetFilters | ProjectQuery, extra: tuple[object, ...] = ()) -> tuple[object, ...]:
        # Bind the effective query, excluding protocol-only name selectors and display options.
        fields = AssetQuery.model_fields if isinstance(query, AssetFilters) else type(query).model_fields
        values = query.model_dump(mode="json", include=set(fields), exclude={"after"})
        canonical = json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return purpose, self.runtime_id, self.instance_id, digest, *extra

    def _sign(self, scope: tuple[object, ...], payload: bytes) -> str:
        body = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
        signed = json.dumps((scope, body), separators=(",", ":"), ensure_ascii=True).encode("ascii")
        return body + "." + hmac.digest(self._key, signed, "sha256").hex()

    def _read(self, scope: tuple[object, ...], token: str) -> bytes:
        body, dot, signature = token.partition(".")
        signed = json.dumps((scope, body), separators=(",", ":"), ensure_ascii=True).encode("ascii")
        if not dot or not hmac.compare_digest(signature, hmac.digest(self._key, signed, "sha256").hex()):
            raise ValueError("invalid cursor")
        return base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))

    def list_key(self, query: AssetQuery | ProjectQuery, *, purpose: str = "list") -> AssetPageKey | None:
        if query.after is MISSING:
            return None
        try:
            values = json.loads(self._read(self._scope(purpose, query), query.after))
            if not isinstance(values, list) or len(values) != 2:
                raise ValueError("invalid cursor")
            sort_value, asset_id = values
            if sort_value is not None and not isinstance(sort_value, str):
                raise ValueError("invalid cursor")
            if isinstance(asset_id, bool) or not isinstance(asset_id, int) or asset_id <= 0:
                raise ValueError("invalid cursor")
            return AssetPageKey(sort_value, asset_id)
        except (ValueError, TypeError, json.JSONDecodeError):
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None

    def list_cursor(self, query: AssetQuery | ProjectQuery, key: AssetPageKey | None, *, purpose: str = "list") -> str | None:
        if key is None:
            return None
        payload = json.dumps((key.sort_value, key.asset_id), separators=(",", ":")).encode("utf-8")
        return self._sign(self._scope(purpose, query), payload)

    def scoped_key(self, purpose: str, query: AssetFilters, after: OpaqueToken | object, extra: tuple[object, ...] = ()) -> int | None:
        if after is MISSING:
            return None
        try:
            value = json.loads(self._read(self._scope(purpose, query, extra), after))
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError("invalid cursor")
            return value
        except (ValueError, TypeError, json.JSONDecodeError):
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"fields": {"after": "invalid_cursor"}}) from None

    def scoped_cursor(self, purpose: str, query: AssetFilters, key: int | None, extra: tuple[object, ...] = ()) -> str | None:
        if key is None:
            return None
        return self._sign(self._scope(purpose, query, extra), str(key).encode("ascii"))

    def confirmation(self, purpose: str, scope: tuple[object, ...]) -> str:
        expires_at = monotonic_ns() + DELETE_CONFIRMATION_TTL_SECONDS * 1_000_000_000
        return self._sign(("confirmation", self.runtime_id, self.instance_id, purpose, *scope), str(expires_at).encode("ascii"))

    def verify_confirmation(self, purpose: str, scope: tuple[object, ...], token: str) -> None:
        try:
            expires_at = int(self._read(("confirmation", self.runtime_id, self.instance_id, purpose, *scope), token))
            if expires_at <= monotonic_ns():
                raise ValueError("expired confirmation")
        except (ValueError, TypeError):
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "confirmation_invalid"}) from None
