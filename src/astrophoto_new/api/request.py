"""Bounded aiohttp input and validation of detached request data."""

from dataclasses import dataclass

from aiohttp import web
from pydantic import BaseModel, ValidationError

from ..core.config.http import READ_CHUNK_BYTES
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError, FailureEvidence
from ..core.json_codec import JsonObjectRequired, decode_json_object
from ..schemas.common import InputModel, QueryModel
from .errors import field_reason


def invalid(location: str, reason: str, field: str | None = None) -> AstroPhotoError:
    details = {"location": location, "validation_type": reason}
    if field is not None:
        details["field"] = field
    return AstroPhotoError(ErrorCode.INVALID_REQUEST, details=details, diagnostic=FailureEvidence("validate_input", reason))


async def read_json_body(request: web.Request, limit: int) -> bytes:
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
    async for chunk in request.content.iter_chunked(min(READ_CHUNK_BYTES, limit + 1)):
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
    except JsonObjectRequired as exc:
        raise invalid("body", "object_required") from exc
    except ValueError as exc:
        raise invalid("body", "invalid_json") from exc


def _validate[T: BaseModel](
    model: type[T] | None,
    value: dict[str, object] | dict[str, str],
    location: str,
    context: dict[str, object],
    field_error: ErrorCode | None,
) -> T | None:
    if model is None:
        if value:
            raise invalid(location, "unexpected")
        return None
    try:
        return model.model_validate(value, context=context)
    except ValidationError as exc:
        issues = exc.errors(include_input=False, include_context=False, include_url=False)
        if field_error is not None:
            if location == "query" and any(issue["type"] == "extra_forbidden" for issue in issues):
                raise invalid(location, "unknown_field") from exc
            fields = {}
            for issue in issues:
                key = issue["loc"][0] if issue["loc"] else None
                if isinstance(key, str) and key in model.model_fields:
                    fields.setdefault(key, field_reason(issue["type"]))
            raise AstroPhotoError(
                field_error, details={"fields": fields}, diagnostic=FailureEvidence("validate_input", "invalid_fields")
            ) from exc
        issue = issues[0]
        key = issue["loc"][0] if issue["loc"] else None
        # Unknown input keys may be arbitrary user text.
        field = key if isinstance(key, str) and key in model.model_fields else None
        raise invalid(location, issue["type"], field) from exc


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
        field_error: ErrorCode | None = None,
    ) -> JsonInput:
        context: dict[str, object] = {"agent": agent}
        path = _validate(path_model, self.path, "path", context, field_error)
        context["path"] = path
        query_data = dict(self.query)
        if len(query_data) != len(self.query):
            raise invalid("query", "duplicate")
        query = _validate(query_model, query_data, "query", context, field_error)
        context["query"] = query
        body = _validate(body_model, decode_body(self.body, required=required), "body", context, field_error)
        return JsonInput(path, query, body)
