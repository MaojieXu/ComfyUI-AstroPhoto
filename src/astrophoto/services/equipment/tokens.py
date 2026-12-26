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

from ...core.constants import DELETE_CONFIRMATION_TTL_NS, TOKEN_SIGNING_KEY_LENGTH_BYTES
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.repositories.equipment.queries import EquipmentPageCursor
from ...domain.equipment import normalize_search_name_key
from ...schemas.equipment import EquipmentListInput
from ...schemas.equipment_common import CursorPageInput, EquipmentListQueryInput, EquipmentUsageInput
from ...schemas.schema_models import ResourceIdentifierValue

# Covers a case-folded 128-character name, integer ID, encoding and signature.
MAX_EQUIPMENT_TOKEN_CHARACTERS = 4096

# Plain IDs continue setup references or setup assets. Only mixed device pages
# need to distinguish an asset ID from a setup ID with the same value.
type EquipmentUsageCursor = ResourceIdentifierValue | tuple[Literal["asset"], ResourceIdentifierValue]


class EquipmentDeletionScope(NamedTuple):
    """Rebuild from current facts in the write transaction, never from client claims."""

    deletion_resource_kind: Literal["equipment", "equipment_setups"]
    deletion_resource_id: int
    profile_row_version: int
    # Linked device IDs in member order. Status does not change deletion scope.
    setup_member_ids: tuple[int, ...] = ()


_LIST_CURSOR_ADAPTER = TypeAdapter(tuple[str, ResourceIdentifierValue])
_USAGE_CURSOR_ADAPTER = TypeAdapter(EquipmentUsageCursor)


def _build_list_scope(equipment_list_query: EquipmentListQueryInput) -> tuple[str, ...]:
    """Collect normalized list filters and sorting for signing or verification.

    Args:
        equipment_list_query: Equipment or setup list filters and sorting.

    Returns:
        The normalized scope values included in token authentication.
    """
    if isinstance(equipment_list_query, EquipmentListInput):
        list_resource_kind = "equipment"
        filter_equipment_type = "" if equipment_list_query.equipment_type_filter is MISSING else equipment_list_query.equipment_type_filter
    else:
        list_resource_kind, filter_equipment_type = "equipment_setups", ""
    return (
        list_resource_kind,
        filter_equipment_type,
        normalize_search_name_key(equipment_list_query.search_query_text),
        "" if equipment_list_query.exact_profile_name is MISSING else normalize_search_name_key(equipment_list_query.exact_profile_name),
        equipment_list_query.profile_status_filter,
        equipment_list_query.sort_field_name,
        equipment_list_query.sort_direction_value,
    )


def _build_usage_scope(target_resource_identifier: int, usage_page_query: CursorPageInput) -> tuple[int, str]:
    """Collect one usage target and its relation for signing or verification.

    Args:
        target_resource_identifier: Device or setup identifier being queried.
        usage_page_query: Equipment or setup usage page input.

    Returns:
        Target identifier and normalized relation scope values.
    """
    if not isinstance(usage_page_query, EquipmentUsageInput):
        return target_resource_identifier, "setup_assets"
    return (
        target_resource_identifier,
        "" if usage_page_query.usage_relation_kind is MISSING else usage_page_query.usage_relation_kind,
    )


@dataclass(frozen=True, slots=True)
class EquipmentTokenCodec:
    """Sign and verify scoped pagination cursors and deletion confirmations."""

    runtime_instance_identifier: str
    library_instance_identifier: str
    _signing_key_bytes: bytes = field(default_factory=lambda: secrets.token_bytes(TOKEN_SIGNING_KEY_LENGTH_BYTES), repr=False)
    monotonic_ns_callback: Callable[[], int] = field(default=monotonic_ns, repr=False)

    def _build_token_signature(
        self,
        token_purpose_name: str,
        token_scope_values: tuple[object, ...],
        signed_payload_text: str,
    ) -> str:
        """Create an HMAC signature over purpose, binding context, and payload.

        Args:
            token_purpose_name: Operation family separating lists, usage, and delete.
            token_scope_values: Current filters, usage target, or deletion facts.
            signed_payload_text: Encoded public payload covered by the signature.

        Returns:
            The hexadecimal HMAC-SHA256 digest.
        """
        # Scope is authenticated but never copied into the public token.
        serialized_token_message = json.dumps(
            (
                token_purpose_name,
                self.runtime_instance_identifier,
                self.library_instance_identifier,
                token_scope_values,
                signed_payload_text,
            ),
            separators=(",", ":"),
        )
        return hmac.digest(
            self._signing_key_bytes,
            serialized_token_message.encode("ascii"),
            "sha256",
        ).hex()

    def _encode_signed_token(
        self,
        token_purpose_name: str,
        token_scope_values: tuple[object, ...],
        signed_payload_text: str,
    ) -> str:
        """Append the authenticated signature to one encoded payload."""
        return f"{signed_payload_text}.{self._build_token_signature(token_purpose_name, token_scope_values, signed_payload_text)}"

    def _verify_token_payload(
        self,
        token_purpose_name: str,
        token_scope_values: tuple[object, ...],
        signed_token_text: str,
    ) -> str:
        """Check bounded ASCII input and return the authenticated payload.

        Args:
            token_purpose_name: Operation family required for this token.
            token_scope_values: Exact binding context required for this token.
            signed_token_text: Complete payload and signature supplied by a caller.

        Returns:
            The authenticated public payload text.
        """
        if len(signed_token_text) > MAX_EQUIPMENT_TOKEN_CHARACTERS or not signed_token_text.isascii():
            raise ValueError("Invalid token")
        signed_payload_text, _, token_signature_digest = signed_token_text.partition(".")
        if not hmac.compare_digest(
            token_signature_digest,
            self._build_token_signature(token_purpose_name, token_scope_values, signed_payload_text),
        ):
            raise ValueError("Invalid signature")
        return signed_payload_text

    def _encode_page_cursor(
        self,
        token_purpose_name: str,
        token_scope_values: tuple[object, ...],
        next_page_key: EquipmentPageCursor | EquipmentUsageCursor | None,
    ) -> str | None:
        """Encode and sign one non-empty page continuation position.

        Args:
            token_purpose_name: Operation family for the page continuation.
            token_scope_values: Query or target scope bound to the cursor.
            next_page_key: Last returned position or None when the page has no successor.

        Returns:
            A signed cursor token, or None when no continuation exists.
        """
        if next_page_key is None:
            return None
        encoded_cursor_payload = base64.urlsafe_b64encode(json.dumps(next_page_key, ensure_ascii=False).encode()).decode("ascii")
        return self._encode_signed_token(token_purpose_name, token_scope_values, encoded_cursor_payload)

    def _decode_page_cursor[TCursorValue](
        self,
        token_purpose_name: str,
        token_scope_values: tuple[object, ...],
        encoded_cursor_token: str,
        cursor_value_adapter: TypeAdapter[TCursorValue],
    ) -> TCursorValue:
        """Decode one authenticated cursor or raise a stable validation error.

        Args:
            token_purpose_name: Operation family required for this cursor.
            token_scope_values: Exact query or target scope required for it.
            encoded_cursor_token: Caller-supplied signed cursor text.
            cursor_value_adapter: Pydantic adapter for the decoded key shape.

        Returns:
            The typed continuation key encoded in the cursor.
        """
        try:
            encoded_cursor_payload = self._verify_token_payload(token_purpose_name, token_scope_values, encoded_cursor_token)
            return cursor_value_adapter.validate_json(
                base64.b64decode(encoded_cursor_payload, altchars=b"-_", validate=True),
                strict=True,
            )
        except ValueError:
            raise AstroPhotoError(
                ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED,
                public_error_details={"fields": {"after": "invalid_cursor"}},
            ) from None

    def encode_list_cursor(
        self,
        equipment_list_query: EquipmentListQueryInput,
        next_page_key: EquipmentPageCursor | None,
    ) -> str | None:
        """Encode a continuation cursor bound to normalized list filters."""
        return self._encode_page_cursor("list", _build_list_scope(equipment_list_query), next_page_key)

    def decode_list_cursor(self, equipment_list_query: EquipmentListQueryInput) -> EquipmentPageCursor | None:
        """Verify and decode a list continuation cursor from its bound scope.

        Args:
            equipment_list_query: Current query carrying the optional cursor.

        Returns:
            The authenticated repository cursor key, or None for the first page.
        """
        if equipment_list_query.after_page_cursor is MISSING:
            return None
        return self._decode_page_cursor(
            "list",
            _build_list_scope(equipment_list_query),
            equipment_list_query.after_page_cursor,
            _LIST_CURSOR_ADAPTER,
        )

    def encode_usage_cursor(
        self,
        target_resource_identifier: int,
        usage_page_query: CursorPageInput,
        next_page_key: EquipmentUsageCursor | None,
    ) -> str | None:
        """Encode a usage cursor bound to one target and relation scope."""
        return self._encode_page_cursor(
            "usage",
            _build_usage_scope(target_resource_identifier, usage_page_query),
            next_page_key,
        )

    def decode_usage_cursor(
        self,
        target_resource_identifier: int,
        usage_page_query: CursorPageInput,
    ) -> EquipmentUsageCursor | None:
        """Verify and decode a usage cursor for the exact target and relation.

        Args:
            target_resource_identifier: Device or setup identifier being queried.
            usage_page_query: Current query carrying the optional cursor.

        Returns:
            The authenticated continuation key, or None for the first page.
        """
        if usage_page_query.after_page_cursor is MISSING:
            return None
        return self._decode_page_cursor(
            "usage",
            _build_usage_scope(target_resource_identifier, usage_page_query),
            usage_page_query.after_page_cursor,
            _USAGE_CURSOR_ADAPTER,
        )

    def create_deletion_confirmation(self, equipment_deletion_scope: EquipmentDeletionScope) -> str:
        """Create a short-lived confirmation bound to current deletion facts.

        Args:
            equipment_deletion_scope: Resource revision and ordered member facts.

        Returns:
            A signed confirmation token with a monotonic expiry.
        """
        expiry_monotonic_ns = self.monotonic_ns_callback() + DELETE_CONFIRMATION_TTL_NS
        return self._encode_signed_token("delete", equipment_deletion_scope, str(expiry_monotonic_ns))

    def verify_deletion_confirmation(
        self,
        equipment_deletion_scope: EquipmentDeletionScope,
        deletion_confirmation_token: str,
    ) -> None:
        """Require a live confirmation minted for the exact current scope.

        Args:
            equipment_deletion_scope: Current resource revision and member facts.
            deletion_confirmation_token: Caller-supplied signed confirmation.
        """
        try:
            expiry_monotonic_ns = int(
                self._verify_token_payload(
                    "delete",
                    equipment_deletion_scope,
                    deletion_confirmation_token,
                )
            )
            if expiry_monotonic_ns <= self.monotonic_ns_callback():
                raise ValueError("Expired confirmation")
        except ValueError:
            raise AstroPhotoError(
                ApplicationErrorCode.EQUIPMENT_CONFLICT,
                public_error_details={"reason": "confirmation_invalid"},
            ) from None
