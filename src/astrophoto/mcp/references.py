"""Short wire references for top-level MCP fields. Services still verify the original values."""

from collections import OrderedDict
from contextvars import ContextVar
from secrets import randbelow
from threading import Lock
from typing import Any, NamedTuple

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.exceptions import AstroPhotoError

MINIMUM_SHORT_REFERENCE_IDENTIFIER = 1
MAXIMUM_SHORT_REFERENCE_IDENTIFIER = 99_999_999
MAX_MCP_REFERENCES = 8192
mcp_session_scope: ContextVar[str | None] = ContextVar("mcp_session", default=None)
REFERENCE_INPUT_FIELD_NAMES = ("preview_id", "destination", "confirmation", "after")
REFERENCE_OUTPUT_FIELD_NAMES = ("preview_id", "destination", "confirmation", "next_cursor")


def project_reference_schema(
    json_schema_document: dict[str, Any],
    *,
    is_output_schema: bool,
    raw_protocol_fields: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Replace declared reference strings with short integer wire identifiers.

    Args:
        json_schema_document: Mutable JSON schema describing one operation model.
        is_output_schema: Whether output reference fields should be projected.
        raw_protocol_fields: Protocol fields excluded from integer reference projection.

    Returns:
        Updated JSON schema document with projected reference fields.
    """
    # RootModel unions (repair and operation receipts) place their variants in $defs.
    reference_field_names = REFERENCE_OUTPUT_FIELD_NAMES if is_output_schema else REFERENCE_INPUT_FIELD_NAMES
    for schema_model_mapping in (json_schema_document, *json_schema_document.get("$defs", {}).values()):
        schema_properties_mapping = schema_model_mapping.get("properties", {})
        for protocol_field_name in reference_field_names:
            if protocol_field_name not in schema_properties_mapping or protocol_field_name in raw_protocol_fields:
                continue
            original_field_schema = schema_properties_mapping[protocol_field_name]
            integer_reference_schema = {"type": "integer", "minimum": MINIMUM_SHORT_REFERENCE_IDENTIFIER}
            if {"type": "null"} in original_field_schema.get("anyOf", []):
                schema_properties_mapping[protocol_field_name] = {"anyOf": [integer_reference_schema, {"type": "null"}]}
                if "default" in original_field_schema:
                    schema_properties_mapping[protocol_field_name]["default"] = original_field_schema["default"]
            else:
                schema_properties_mapping[protocol_field_name] = integer_reference_schema
    return json_schema_document


class _WireReferenceRecord(NamedTuple):
    """Bind the original value to its session, library and protocol purpose."""

    mcp_session_identifier: str | None
    library_instance_identifier: str | None
    output_field_name: str
    original_reference_value: str


class WireReferenceRegistry:
    """Store short wire identifiers for original top-level MCP reference values."""

    def __init__(self) -> None:
        """Initialize thread-safe reference state for one listener."""
        self._reference_state_lock = Lock()
        self._reference_records_by_id: OrderedDict[int, _WireReferenceRecord] = OrderedDict()
        self._reference_ids_by_identity: dict[_WireReferenceRecord, int] = {}

    def encode_output_references(
        self, wire_response_payload: dict[str, object], library_instance_identifier: str | None
    ) -> dict[str, object]:
        """Encode top-level reference strings as short integer wire identifiers.

        Args:
            wire_response_payload: Serialized output payload to update in place.
            library_instance_identifier: Library identity owning the response.

        Returns:
            The wire payload with encoded output references.
        """
        for output_field_name in REFERENCE_OUTPUT_FIELD_NAMES:
            original_reference_value = wire_response_payload.get(output_field_name)
            if not isinstance(original_reference_value, str):
                continue
            output_reference_record = _WireReferenceRecord(
                mcp_session_scope.get(),
                library_instance_identifier,
                output_field_name,
                original_reference_value,
            )
            with self._reference_state_lock:
                numeric_reference_key = self._reference_ids_by_identity.get(output_reference_record)
                if numeric_reference_key is None:
                    while True:
                        numeric_reference_key = MINIMUM_SHORT_REFERENCE_IDENTIFIER + randbelow(MAXIMUM_SHORT_REFERENCE_IDENTIFIER)
                        if numeric_reference_key not in self._reference_records_by_id:
                            break
                    if len(self._reference_records_by_id) >= MAX_MCP_REFERENCES:
                        _, evicted_reference_record = self._reference_records_by_id.popitem(last=False)
                        del self._reference_ids_by_identity[evicted_reference_record]
                    self._reference_ids_by_identity[output_reference_record] = numeric_reference_key
                    self._reference_records_by_id[numeric_reference_key] = output_reference_record
                else:
                    self._reference_records_by_id.move_to_end(numeric_reference_key)
                wire_response_payload[output_field_name] = numeric_reference_key
        return wire_response_payload

    def decode_input_references(
        self,
        input_argument_mapping: dict[str, object],
        library_instance_identifier: str | None,
        *,
        raw_protocol_fields: frozenset[str] = frozenset(),
    ) -> dict[str, object]:
        """Decode and validate top-level tool references before model validation.

        Args:
            input_argument_mapping: Raw MCP operation arguments.
            library_instance_identifier: Library identity required by the reference.
            raw_protocol_fields: Protocol fields excluded from reference decoding.

        Returns:
            A copy of the arguments with valid references restored.

        Raises:
            AstroPhotoError: If a provided reference identifier cannot be resolved.
        """
        decoded_argument_mapping = input_argument_mapping.copy()
        for reference_field_name in REFERENCE_INPUT_FIELD_NAMES:
            provided_reference_key = input_argument_mapping.get(reference_field_name)
            if provided_reference_key is None or reference_field_name in raw_protocol_fields:
                continue
            reference_kind_name = "next_cursor" if reference_field_name == "after" else reference_field_name
            if type(provided_reference_key) is int:
                with self._reference_state_lock:
                    stored_reference_record = self._reference_records_by_id.get(provided_reference_key)
                    if (
                        stored_reference_record is not None
                        and stored_reference_record.mcp_session_identifier == mcp_session_scope.get()
                        and stored_reference_record.library_instance_identifier == library_instance_identifier
                        and stored_reference_record.output_field_name == reference_kind_name
                    ):
                        self._reference_records_by_id.move_to_end(provided_reference_key)
                        decoded_argument_mapping[reference_field_name] = stored_reference_record.original_reference_value
                        continue
            raise AstroPhotoError(
                ApplicationErrorCode.INVALID_REQUEST,
                public_error_details={"field": reference_field_name, "validation_type": "invalid_reference"},
            )
        return decoded_argument_mapping
