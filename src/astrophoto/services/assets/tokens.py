"""Instance-bound asset cursors and short-lived confirmations for deletion and repair."""

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass, field
from time import monotonic_ns

from pydantic import MISSING

from ...core.constants import DELETE_CONFIRMATION_TTL_NS, TOKEN_SIGNING_KEY_LENGTH_BYTES
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.repositories.assets.projections import AssetPageKey
from ...schemas.assets import AssetFilterInput, AssetPageQueryInput, OpaqueCursorTokenValue

MAX_ASSET_TOKEN_LENGTH_BYTES = 4096


@dataclass(frozen=True, slots=True)
class AssetTokenManager:
    """Sign and verify continuations and mutation confirmations for one live library."""

    business_runtime_identifier: str
    library_instance_identifier: str
    signing_key_bytes: bytes = field(default_factory=lambda: secrets.token_bytes(TOKEN_SIGNING_KEY_LENGTH_BYTES), repr=False)

    def _build_cursor_scope(
        self,
        token_purpose_name: str,
        asset_query_filters: AssetFilterInput,
        additional_scope_coordinates: tuple[object, ...] = (),
    ) -> tuple[object, ...]:
        """Bind normalized filters, ordering, coordinates, and target identity.

        Args:
            token_purpose_name: Operation category distinguished by signed tokens.
            asset_query_filters: Validated filters and ordering included in the scope.
            additional_scope_coordinates: Target identifiers appended to the scope.

        Returns:
            Ordered scope components used for signing and verification.
        """
        # Only list filters and ordering affect row selection. MCP view fields do not.
        normalized_field_values = asset_query_filters.model_dump(
            mode="json",
            include=set(AssetPageQueryInput.model_fields),
            exclude={"after_page_cursor", "maximum_item_count"},
        )
        for canonical_field_name, canonical_field_value in normalized_field_values.items():
            if isinstance(canonical_field_value, list):
                normalized_field_values[canonical_field_name] = sorted(canonical_field_value)
        canonical_query_text = json.dumps(normalized_field_values, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        query_scope_digest = hashlib.sha256(canonical_query_text.encode("utf-8")).hexdigest()
        return (
            token_purpose_name,
            self.business_runtime_identifier,
            self.library_instance_identifier,
            query_scope_digest,
            *additional_scope_coordinates,
        )

    def _build_confirmation_scope(self, token_purpose_name: str, confirmation_target_scope: tuple[object, ...]) -> tuple[object, ...]:
        """Bind a destructive operation to the caller's target facts and the live library.

        Args:
            token_purpose_name: Deletion or repair operation requiring confirmation.
            confirmation_target_scope: Caller and target state supplied by the operation.
        """
        return (
            "confirmation",
            self.business_runtime_identifier,
            self.library_instance_identifier,
            token_purpose_name,
            *confirmation_target_scope,
        )

    def _build_token_signature(self, validated_token_scope: tuple[object, ...], payload_body_text: str) -> str:
        """Authenticate the ordered scope and exact public payload text.

        Args:
            validated_token_scope: Scope resolved independently of the public token.
            payload_body_text: URL-safe payload without padding.

        Returns:
            Hexadecimal signature shared by token creation and verification.
        """
        signed_message_bytes = json.dumps((validated_token_scope, payload_body_text), separators=(",", ":"), ensure_ascii=True).encode(
            "ascii"
        )
        return hmac.digest(self.signing_key_bytes, signed_message_bytes, "sha256").hex()

    def _build_signed_token(self, validated_token_scope: tuple[object, ...], encoded_payload_bytes: bytes) -> str:
        """Append an authenticated signature to an encoded token payload.

        Args:
            validated_token_scope: Canonical identity and operation scope.
            encoded_payload_bytes: Payload bytes that remain opaque to callers.

        Returns:
            URL-safe payload text followed by its hexadecimal signature.
        """
        payload_body_text = base64.urlsafe_b64encode(encoded_payload_bytes).decode("ascii").rstrip("=")
        return payload_body_text + "." + self._build_token_signature(validated_token_scope, payload_body_text)

    def _verify_token_payload(self, validated_token_scope: tuple[object, ...], encoded_token_text: str) -> bytes:
        """Verify a bounded token and decode its payload bytes.

        Args:
            validated_token_scope: Canonical identity and operation scope.
            encoded_token_text: Client-supplied payload and signature text.

        Returns:
            Decoded payload bytes after signature verification.

        Raises:
            ValueError: If the token is oversized, non-ASCII, or fails verification.
        """
        if len(encoded_token_text) > MAX_ASSET_TOKEN_LENGTH_BYTES or not encoded_token_text.isascii():
            raise ValueError("invalid cursor")
        payload_body_text, separator_character_text, encoded_signature_text = encoded_token_text.partition(".")
        if not separator_character_text or not hmac.compare_digest(
            encoded_signature_text, self._build_token_signature(validated_token_scope, payload_body_text)
        ):
            raise ValueError("invalid cursor")
        return base64.urlsafe_b64decode(payload_body_text + "=" * (-len(payload_body_text) % 4))

    def decode_list_cursor(
        self,
        asset_list_query: AssetPageQueryInput,
        signed_cursor_token: OpaqueCursorTokenValue | MISSING,
        token_purpose_name: str = "list",
    ) -> AssetPageKey | None:
        """Decode a signed continuation into the last returned sort key and ID.

        Args:
            asset_list_query: Current query whose scope must match the token.
            signed_cursor_token: Client-supplied continuation token.
            token_purpose_name: Operation category bound to the token.

        Returns:
            Last sort key and asset identifier, or ``None`` without a continuation.

        Raises:
            AstroPhotoError: If the token is malformed or belongs to another query.
        """
        if signed_cursor_token is MISSING:
            return None
        try:
            decoded_cursor_values = json.loads(
                self._verify_token_payload(
                    self._build_cursor_scope(token_purpose_name, asset_list_query),
                    signed_cursor_token,
                )
            )
            if not isinstance(decoded_cursor_values, list) or len(decoded_cursor_values) != 2:
                raise ValueError("invalid cursor")
            sort_key_value, decoded_asset_identifier = decoded_cursor_values
            if sort_key_value is not None and not isinstance(sort_key_value, str):
                raise ValueError("invalid cursor")
            if isinstance(decoded_asset_identifier, bool) or not isinstance(decoded_asset_identifier, int) or decoded_asset_identifier <= 0:
                raise ValueError("invalid cursor")
            return AssetPageKey(sort_key_value, decoded_asset_identifier)
        except (ValueError, TypeError):
            raise AstroPhotoError(
                ApplicationErrorCode.INVALID_REQUEST, public_error_details={"fields": {"after": "invalid_cursor"}}
            ) from None

    def encode_list_cursor(
        self,
        asset_list_query: AssetPageQueryInput,
        last_asset_key: AssetPageKey | None,
        token_purpose_name: str = "list",
    ) -> str | None:
        """Encode the last returned sort key and ID as a scoped continuation.

        Args:
            asset_list_query: Current query bound to the continuation.
            last_asset_key: Last returned sort key and asset identifier.
            token_purpose_name: Operation category bound to the token.

        Returns:
            Signed continuation text, or ``None`` when no next page exists.
        """
        if last_asset_key is None:
            return None
        encoded_payload_bytes = json.dumps((last_asset_key.asset_sort_value, last_asset_key.asset_record_id), separators=(",", ":")).encode(
            "utf-8"
        )
        return self._build_signed_token(self._build_cursor_scope(token_purpose_name, asset_list_query), encoded_payload_bytes)

    def decode_scoped_cursor(
        self,
        token_purpose_name: str,
        asset_query_filters: AssetFilterInput,
        signed_cursor_token: OpaqueCursorTokenValue | MISSING,
        additional_scope_coordinates: tuple[object, ...] = (),
    ) -> int | None:
        """Decode a continuation bound to one object and coordinate tuple.

        Args:
            token_purpose_name: Operation category bound to the token.
            asset_query_filters: Current filters bound to the token.
            signed_cursor_token: Client-supplied continuation token.
            additional_scope_coordinates: Target identifiers bound to the token.

        Returns:
            Decoded non-negative position or identifier, or ``None`` without a token.

        Raises:
            AstroPhotoError: If the token is malformed or its scope no longer matches.
        """
        if signed_cursor_token is MISSING:
            return None
        try:
            decoded_cursor_position = json.loads(
                self._verify_token_payload(
                    self._build_cursor_scope(token_purpose_name, asset_query_filters, additional_scope_coordinates),
                    signed_cursor_token,
                )
            )
            if isinstance(decoded_cursor_position, bool) or not isinstance(decoded_cursor_position, int) or decoded_cursor_position < 0:
                raise ValueError("invalid cursor")
            return decoded_cursor_position
        except (ValueError, TypeError):
            raise AstroPhotoError(
                ApplicationErrorCode.INVALID_REQUEST, public_error_details={"fields": {"after": "invalid_cursor"}}
            ) from None

    def encode_scoped_cursor(
        self,
        token_purpose_name: str,
        asset_query_filters: AssetFilterInput,
        last_item_position: int | None,
        additional_scope_coordinates: tuple[object, ...] = (),
    ) -> str | None:
        """Encode a continuation bound to one object and coordinate tuple.

        Args:
            token_purpose_name: Operation category bound to the token.
            asset_query_filters: Current filters bound to the token.
            last_item_position: Last file or source position, or the last referenced asset ID.
            additional_scope_coordinates: Target identifiers bound to the token.

        Returns:
            Signed continuation text, or ``None`` when no next page exists.
        """
        if last_item_position is None:
            return None
        return self._build_signed_token(
            self._build_cursor_scope(token_purpose_name, asset_query_filters, additional_scope_coordinates),
            str(last_item_position).encode("ascii"),
        )

    def create_confirmation_token(self, token_purpose_name: str, confirmation_target_scope: tuple[object, ...]) -> str:
        """Create a short-lived confirmation bound to the current target state.

        Args:
            token_purpose_name: Destructive operation category bound to the token.
            confirmation_target_scope: Target state that must still match on use.

        Returns:
            Signed confirmation token with an embedded monotonic expiry.
        """
        expiry_monotonic_ns = monotonic_ns() + DELETE_CONFIRMATION_TTL_NS
        return self._build_signed_token(
            self._build_confirmation_scope(token_purpose_name, confirmation_target_scope),
            str(expiry_monotonic_ns).encode("ascii"),
        )

    def verify_confirmation_token(
        self,
        token_purpose_name: str,
        confirmation_target_scope: tuple[object, ...],
        encoded_token_text: str,
    ) -> None:
        """Require an unexpired confirmation for the supplied current target state.

        Args:
            token_purpose_name: Destructive operation category bound to the token.
            confirmation_target_scope: Target state that must still match on use.
            encoded_token_text: Client-supplied confirmation token.

        Raises:
            AstroPhotoError: If the token is expired, malformed, or bound to other state.
        """
        try:
            expiry_monotonic_ns = int(
                self._verify_token_payload(
                    self._build_confirmation_scope(token_purpose_name, confirmation_target_scope),
                    encoded_token_text,
                )
            )
            if expiry_monotonic_ns <= monotonic_ns():
                raise ValueError("expired confirmation")
        except (ValueError, TypeError):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, public_error_details={"reason": "confirmation_invalid"}) from None
