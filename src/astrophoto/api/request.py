"""Bounded aiohttp input and validation of detached request data."""

from dataclasses import dataclass

from aiohttp import web
from pydantic import BaseModel, ValidationError

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.details import build_validation_failure
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ..core.json_codec import JsonObjectRequiredError, decode_json_object
from ..schemas.schema_models import ProtocolInputModel, ProtocolQueryModel

HTTP_BODY_CHUNK_BYTES = 8192


def build_invalid_request_error(validation_location_name: str, validation_reason_code: str) -> AstroPhotoError:
    """Build one safe invalid-request error with public location and reason.

    Args:
        validation_location_name: Public request location carrying invalid input.
        validation_reason_code: Safe token classifying the validation failure.

    Returns:
        Invalid-request application error with filtered diagnostic evidence.
    """
    public_error_details = {
        "location": validation_location_name,
        "validation_type": validation_reason_code,
    }
    return AstroPhotoError(
        ApplicationErrorCode.INVALID_REQUEST,
        public_error_details=public_error_details,
        failure_diagnostic_evidence=OperationFailureEvidence("validate_input", validation_reason_code),
    )


async def read_json_body(incoming_http_request: web.Request, maximum_body_byte_count: int) -> bytes:
    """Read a bounded JSON body, giving the host priority for equal byte limits.

    Args:
        incoming_http_request: Incoming aiohttp request whose body is read once.
        maximum_body_byte_count: Route budget in bytes for the complete body.

    Returns:
        Complete request body bytes within the effective byte budget.

    Raises:
        web.HTTPRequestEntityTooLarge: When the effective host limit is exceeded.
        AstroPhotoError: When the route limit or content type is invalid.
    """
    # An upstream middleware may have cached the entire body via Request.read().
    cached_body_bytes = None if incoming_http_request.can_read_body else await incoming_http_request.read()
    if cached_body_bytes == b"":
        return b""
    if incoming_http_request.content_type != "application/json":
        raise build_invalid_request_error("body", "content_type")
    host_maximum_body_bytes = incoming_http_request.client_max_size
    is_host_limit_effective = 0 < host_maximum_body_bytes <= maximum_body_byte_count
    effective_body_limit_bytes = host_maximum_body_bytes if is_host_limit_effective else maximum_body_byte_count

    def build_too_large_error(observed_body_size_bytes: int) -> Exception:
        """Report the error through the owner of the effective limit.

        Args:
            observed_body_size_bytes: Observed or implied body size in bytes.

        Returns:
            Client error matching the owner of the effective byte budget.
        """
        if is_host_limit_effective:
            return web.HTTPRequestEntityTooLarge(max_size=effective_body_limit_bytes, actual_size=observed_body_size_bytes)
        return build_invalid_request_error("body", "body_too_large")

    declared_content_length_bytes = incoming_http_request.content_length
    if declared_content_length_bytes is not None and declared_content_length_bytes > effective_body_limit_bytes:
        raise build_too_large_error(declared_content_length_bytes)
    if cached_body_bytes is not None:
        cached_body_size_bytes = len(cached_body_bytes)
        if cached_body_size_bytes > effective_body_limit_bytes:
            raise build_too_large_error(cached_body_size_bytes)
        return cached_body_bytes

    # Request.read() accumulates all buffered bytes before checking its limit.
    received_body_buffer = bytearray()
    async for body_chunk_bytes in incoming_http_request.content.iter_chunked(min(HTTP_BODY_CHUNK_BYTES, effective_body_limit_bytes + 1)):
        observed_body_size_bytes = len(received_body_buffer) + len(body_chunk_bytes)
        if observed_body_size_bytes > effective_body_limit_bytes:
            raise build_too_large_error(observed_body_size_bytes)
        received_body_buffer.extend(body_chunk_bytes)
    return bytes(received_body_buffer)


def decode_json_body(encoded_body_bytes: bytes, *, is_body_required: bool) -> dict[str, object]:
    """Decode one JSON object body and classify empty or malformed input safely.

    Args:
        encoded_body_bytes: Complete request body bytes encoded as UTF-8 JSON.
        is_body_required: Whether an empty body must be rejected.

    Returns:
        Decoded top-level JSON object mapping, or an empty mapping when optional.
    """
    if not encoded_body_bytes.strip():
        if is_body_required:
            raise build_invalid_request_error("body", "missing")
        return {}
    try:
        return decode_json_object(encoded_body_bytes)
    except JsonObjectRequiredError as json_object_validation_error:
        raise build_invalid_request_error("body", "object_required") from json_object_validation_error
    except ValueError as json_decoding_failure_error:
        raise build_invalid_request_error("body", "invalid_json") from json_decoding_failure_error


def _validate_input_model[T: BaseModel](
    input_model_type: type[T] | None,
    candidate_input_value: dict[str, object] | dict[str, str],
    validation_location_name: str,
) -> T | None:
    """Validate one detached input mapping against its declared model.

    Args:
        input_model_type: Declared Pydantic model, or None when values are forbidden.
        candidate_input_value: Detached path, query, or body mapping to validate.
        validation_location_name: Public request location used in failure details.

    Returns:
        Validated model instance, or None when no model was declared.
    """
    if input_model_type is None:
        if candidate_input_value:
            raise build_invalid_request_error(validation_location_name, "unexpected")
        return None
    try:
        return input_model_type.model_validate(candidate_input_value)
    except ValidationError as pydantic_validation_error:
        raise build_validation_failure(
            input_model_type,
            pydantic_validation_error,
            validation_field_location=validation_location_name,
        ) from pydantic_validation_error


@dataclass(frozen=True, slots=True)
class ValidatedHttpInput:
    """Store validated path, query, and body inputs for one HTTP request."""

    validated_path_input: ProtocolInputModel | None
    validated_query_input: ProtocolQueryModel | None
    validated_body_input: ProtocolInputModel | None


@dataclass(frozen=True, slots=True)
class HttpRequestData:
    """Carry detached raw request values into model validation."""

    raw_path_values: dict[str, str]
    raw_query_parameters: tuple[tuple[str, str], ...]
    request_body_bytes: bytes

    def parse_request_input(
        self,
        *,
        path_input_model: type[ProtocolInputModel] | None,
        query_input_model: type[ProtocolQueryModel] | None,
        body_input_model: type[ProtocolInputModel] | None,
        is_body_required: bool,
    ) -> ValidatedHttpInput:
        """Validate detached path, query, and body inputs without leaking values.

        Args:
            path_input_model: Optional declared model for path parameters.
            query_input_model: Optional declared model for query parameters.
            body_input_model: Optional declared model for the decoded JSON body.
            is_body_required: Whether an empty JSON body must be rejected.

        Returns:
            Validated path, query, and body values for the route action.
        """
        validated_path_input = _validate_input_model(path_input_model, self.raw_path_values, "path")
        query_parameter_map = dict(self.raw_query_parameters)
        if len(query_parameter_map) != len(self.raw_query_parameters):
            raise build_invalid_request_error("query", "duplicate")
        validated_query_input = _validate_input_model(query_input_model, query_parameter_map, "query")
        decoded_body_input = decode_json_body(self.request_body_bytes, is_body_required=is_body_required)
        validated_body_input = _validate_input_model(body_input_model, decoded_body_input, "body")
        return ValidatedHttpInput(
            validated_path_input,
            validated_query_input,
            validated_body_input,
        )
