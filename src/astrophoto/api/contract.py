"""Public HTTP contracts shared by the host dispatcher and API reference."""

import math
from collections.abc import Callable, Mapping
from dataclasses import KW_ONLY, dataclass
from functools import cache
from typing import Annotated, Any

from pydantic import (
    BaseModel, BeforeValidator, ConfigDict, Field, StrictFloat, StrictInt, StringConstraints, TypeAdapter, ValidationError,
)

from ..core.errors import FailureEvidence, StorageError


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class QueryModel(BaseModel):
    # Query parameters arrive as strings; individual fields define their wire format.
    model_config = ConfigDict(extra="ignore")


class OutputModel(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)


class Empty(InputModel):
    """An explicit empty JSON object."""


CanonicalId = Annotated[str, Field(
    min_length=36, max_length=36, pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    json_schema_extra={"format": "uuid"},
)]


class IdPath(InputModel):
    id: CanonicalId


def _finite_number(value):
    try:
        if type(value) in (int, float) and math.isfinite(value):
            return value
    except OverflowError:
        pass
    raise ValueError("a finite number is required")


Number = Annotated[StrictInt | StrictFloat, BeforeValidator(_finite_number)]
NonNegative = Annotated[Number, Field(ge=0)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]


def _host_path(value):
    if not isinstance(value, str):
        raise ValueError("a host path must be a string")
    return value


HostPath = Annotated[str, BeforeValidator(_host_path)]


def _expected_revision(value):
    if type(value) is not int:
        raise ValueError("an expected revision must be an integer")
    return value


ExpectedRevision = Annotated[int, BeforeValidator(_expected_revision)]


@dataclass(frozen=True, slots=True)
class HttpCall:
    path: Any
    query: Any
    body: Any
    agent: bool
    peer: str = ""


@cache
def _adapter(annotation):
    return TypeAdapter(annotation)


@dataclass(frozen=True, slots=True)
class RouteSpec:
    method: str
    path: str
    action: Callable
    status: int = 200
    status_from_result: Callable | None = None
    _: KW_ONLY
    group: str
    auth: str
    path_model: Any = None
    query_model: Any = None
    body_model: Any = None
    response_model: Any = None
    raw: bool = False
    native: bool = False
    json_limit: int = 65536
    caller: str | None = None
    typed: bool = True
    requires_storage: bool = True
    instance_scope: str = "business"
    body_required: bool = False
    unauthorized_response: Callable | None = None
    validation_error: Callable[[ValidationError, str], StorageError] | None = None
    single_query_values: bool = False
    invalid_request_status: int = 422
    quiet: bool = False
    business_result_logged: bool = False

    def __post_init__(self):
        if self.instance_scope not in {"business", "runtime"}:
            raise ValueError(f"{self.path} has an unknown instance scope {self.instance_scope}")
        if self.instance_scope == "runtime" and self.requires_storage:
            raise ValueError(f"{self.path} cannot require the business library in runtime scope")

    def _input(self, model, value, location, context):
        if model is None:
            return None
        try:
            return _adapter(model).validate_python(value, context=context)
        except ValidationError as exc:
            if self.validation_error is not None:
                raise self.validation_error(exc, location) from exc
            error = exc.errors(include_url=False, include_input=False)[0]
            field = error["loc"][0] if error["loc"] else None
            allowed = getattr(model, "model_fields", {})
            # These retired diagnostics keys are known protocol fields, not arbitrary input keys.
            retired = self.path in {"/diagnostics/frontend-errors", "/diagnostics/notifications"} and field in {
                "event_id", "cause_event_id", "notification_generation",
            }
            field = field if isinstance(field, str) and (field in allowed or retired) else None
            details = {"location": location, "validation_type": error["type"]}
            if field is not None:
                details["field"] = field
            if retired:
                raise StorageError(
                    "INVALID_REQUEST", "Reload AstroPhoto before reporting errors or notifications",
                    details=details, diagnostic=FailureEvidence("validate_input", "retired_diagnostics_field"),
                ) from exc
            raise StorageError("INVALID_REQUEST", "Request validation failed", details=details) from exc

    def parse(self, path: Mapping, query: Mapping, body, *, agent: bool) -> HttpCall:
        if self.single_query_values and self.query_model and len(query) != len(set(query)):
            raise StorageError("INVALID_REQUEST")
        context = {"agent": agent}
        context["path"] = self._input(self.path_model, dict(path), "path", context)
        context["query"] = self._input(self.query_model, dict(query), "query", context)
        data = self._input(self.body_model, body, "body", context)
        return HttpCall(context["path"], context["query"], data, agent)

    def serialize(self, result) -> dict:
        # Output validation is a producer error and is deliberately outside input error conversion.
        return dump_output(self.response_model, result)


def dump_output(model, result, *, declared_only=False) -> dict:
    """Normalize a business result to the JSON shape its declared model describes."""
    adapter = _adapter(model)
    value = adapter.validate_python(result, extra="ignore" if declared_only else None)
    return adapter.dump_python(value, mode="json", by_alias=True, exclude_unset=True)
