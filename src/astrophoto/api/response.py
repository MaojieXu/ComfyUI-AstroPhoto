"""Serialize public JSON results before constructing the aiohttp response."""

import json
from collections.abc import Callable

from aiohttp import web
from pydantic import TypeAdapter

from ..core.receipts import CommittedWriteReceipt
from ..schemas.schema_models import ProtocolOutputModel
from .errors import build_internal_error

type ResponseStatusSelector = int | Callable[[dict[str, object]], int]


def encode_json_result(
    candidate_response_payload: object,
    response_model_adapter: TypeAdapter[ProtocolOutputModel] | None,
    response_status_selector: ResponseStatusSelector,
    request_correlation_id: str,
) -> tuple[int, bytes]:
    """Validate one public result model and encode its JSON response bytes.

    Args:
        candidate_response_payload: Action result or confirmed write receipt to encode.
        response_model_adapter: Declared output model adapter, when JSON is returned.
        response_status_selector: Fixed status code or selector based on public values.
        request_correlation_id: Request identifier appended to serialized JSON.

    Returns:
        Final HTTP status code and encoded response body bytes.
    """
    confirmed_write_receipt = candidate_response_payload if isinstance(candidate_response_payload, CommittedWriteReceipt) else None
    try:
        if response_status_selector == 204:
            return 204, b""
        if response_model_adapter is None:
            raise ValueError("JSON response model required")
        validated_response_model = response_model_adapter.validate_python(
            confirmed_write_receipt.confirmed_write_result if confirmed_write_receipt else candidate_response_payload,
            extra="ignore",
        )
        public_serialized_fields = response_model_adapter.dump_python(
            validated_response_model,
            mode="json",
            by_alias=True,
            exclude_unset=True,
            warnings="error",
        )
        response_status_code = (
            response_status_selector(public_serialized_fields) if callable(response_status_selector) else response_status_selector
        )
        if not 200 <= response_status_code < 300:
            raise ValueError("Expected a success status")
        if response_status_code == 204:
            return response_status_code, b""
        response_field_mapping = {
            **public_serialized_fields,
            "request_id": request_correlation_id,
        }
        return response_status_code, json.dumps(response_field_mapping, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
            "utf-8"
        )
    except Exception as serialization_failure_error:
        if confirmed_write_receipt:
            raise confirmed_write_receipt.build_receipt_error() from serialization_failure_error
        raise build_internal_error("serialize_response") from serialization_failure_error


def build_json_response(response_status_code: int, encoded_response_body: bytes) -> web.Response:
    """Construct one JSON response with the declared HTTP status code.

    Args:
        response_status_code: Final HTTP status code for the response.
        encoded_response_body: Serialized JSON bytes for non-empty responses.

    Returns:
        aiohttp response carrying the approved content type and status.
    """
    if response_status_code == 204:
        return web.Response(status=response_status_code)
    return web.Response(
        status=response_status_code,
        body=encoded_response_body,
        content_type="application/json",
        charset="utf-8",
    )
