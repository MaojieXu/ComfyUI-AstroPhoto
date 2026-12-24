"""Bounded aiohttp input and validation of detached request data."""

from dataclasses import dataclass

from aiohttp import web
from pydantic import BaseModel, ValidationError

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.details import build_validation_failure
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence
from ..core.json_codec import JsonObjectRequiredError, decode_json_object
from ..schemas.common import InputModel, QueryModel

HTTP_BODY_CHUNK_BYTES = 8192


def invalid(location: str, reason: str) -> AstroPhotoError:
    details = {"location": location, "validation_type": reason}
    return AstroPhotoError(
        ApplicationErrorCode.INVALID_REQUEST, details=details, diagnostic=OperationFailureEvidence("validate_input", reason)
    )


async def read_json_body(request: web.Request, limit: int) -> bytes:
    """Read a bounded JSON body, respecting any stricter host byte limit."""
    # An upstream middleware may have cached the entire body via Request.read().
    cached = None if request.can_read_body else await request.read()
    if cached == b"":
        return b""
    if request.content_type != "application/json":
        raise invalid("body", "content_type")
    host_limit = request.client_max_size
    host_limited = 0 < host_limit <= limit
    if host_limited:
        limit = host_limit

    def too_large(size: int) -> Exception:
        """Report the error through the owner of the effective limit."""
        if host_limited:
            return web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=size)
        return invalid("body", "body_too_large")

    if request.content_length is not None and request.content_length > limit:
        raise too_large(request.content_length)
    if cached is not None:
        if len(cached) > limit:
            raise too_large(len(cached))
        return cached

    # Request.read() accumulates all buffered bytes before checking its limit.
    data = bytearray()
    async for chunk in request.content.iter_chunked(min(HTTP_BODY_CHUNK_BYTES, limit + 1)):
        if len(data) + len(chunk) > limit:
            raise too_large(len(data) + len(chunk))
        data.extend(chunk)
    return bytes(data)


def decode_body(data: bytes, *, required: bool) -> dict[str, object]:
    if not data.strip():
        if required:
            raise invalid("body", "missing")
        return {}
    try:
        return decode_json_object(data)
    except JsonObjectRequiredError as exc:
        raise invalid("body", "object_required") from exc
    except ValueError as exc:
        raise invalid("body", "invalid_json") from exc


def _validate[T: BaseModel](
    model: type[T] | None,
    value: dict[str, object] | dict[str, str],
    location: str,
    context: dict[str, object],
) -> T | None:
    if model is None:
        if value:
            raise invalid(location, "unexpected")
        return None
    try:
        return model.model_validate(value, context=context)
    except ValidationError as exc:
        raise build_validation_failure(model, exc, validation_field_location=location) from exc


@dataclass(frozen=True, slots=True)
class JsonInput:
    path: InputModel | None
    query: QueryModel | None
    body: InputModel | None


@dataclass(frozen=True, slots=True)
class RequestData:
    path: dict[str, str]
    query: tuple[tuple[str, str], ...]
    body: bytes

    def parse(
        self,
        *,
        path_model: type[InputModel] | None,
        query_model: type[QueryModel] | None,
        body_model: type[InputModel] | None,
        required: bool,
        agent: bool,
    ) -> JsonInput:
        context: dict[str, object] = {"agent": agent}
        path = _validate(path_model, self.path, "path", context)
        context["path"] = path
        query_data = dict(self.query)
        if len(query_data) != len(self.query):
            raise invalid("query", "duplicate")
        query = _validate(query_model, query_data, "query", context)
        context["query"] = query
        body = _validate(body_model, decode_body(self.body, required=required), "body", context)
        return JsonInput(path, query, body)
