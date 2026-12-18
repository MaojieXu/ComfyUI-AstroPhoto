"""Build AstroPhoto handlers without changing the host application or its middleware."""

import asyncio
import inspect
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from functools import partial
from types import UnionType
from typing import Literal

from aiohttp import web
from pydantic import TypeAdapter

from ..core.concurrency import run_blocking
from ..core.config.http import DEFAULT_JSON_LIMIT
from ..core.error_catalog import ErrorCategory, ErrorCode
from ..runtime import Runtime
from ..schemas.common import InputModel, OutputModel, QueryModel
from .dependencies import RequestContext, Scope, bind
from .errors import error_response, internal_error, request_failure
from .middleware.logging import RequestLog
from .middleware.security import RUNTIME_HEADER, AccessPolicy, BrowserTarget, Caller, CallerKind, authorize
from .request import JsonInput, RequestData, invalid, read_json_body
from .response import ResultStatus, encode_result, json_response

BASE = "/astrophoto/v1"


@dataclass(frozen=True, slots=True, kw_only=True)
class JsonRoute:
    method: str
    path: str
    action: Callable[[RequestContext, JsonInput], object]
    policy: AccessPolicy
    response_model: type[OutputModel] | UnionType | None
    target: BrowserTarget | None = None
    scope: Scope = Scope.STORAGE
    caller: CallerKind | None = None
    field_error: ErrorCode | None = None
    status: ResultStatus = 200
    path_model: type[InputModel] | None = None
    query_model: type[QueryModel] | None = None
    body_model: type[InputModel] | None = None
    body_required: bool = False
    body_limit: int = DEFAULT_JSON_LIMIT
    invalid_status: Literal[400, 422] = 422
    poll: bool = False


@dataclass(slots=True)
class NativeResponse:
    """Attach correlation headers before a stream or WebSocket starts sending."""

    headers: dict[str, str]
    stream: web.StreamResponse | None = None

    async def prepare(self, request: web.Request, response: web.StreamResponse) -> None:
        if response.status == 403:
            self.headers.pop(RUNTIME_HEADER, None)
        response.headers.update(self.headers)
        self.stream = response
        await response.prepare(request)


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeRoute:
    target: BrowserTarget | None = None
    method: str
    path: str
    action: Callable[[web.Request, RequestContext, NativeResponse], Awaitable[web.StreamResponse]]
    policy: AccessPolicy
    scope: Scope = Scope.RUNTIME
    caller: CallerKind | None = None
    poll: bool = False


type Route = JsonRoute | NativeRoute


def _json_handler(runtime: Runtime, route: JsonRoute):
    if (route.status == 204) != (route.response_model is None):
        raise ValueError("Only 204 routes omit the response model")
    if route.body_limit < 0 or (route.body_required and route.body_model is None):
        raise ValueError("Invalid JSON body declaration")
    if route.field_error is not None and route.field_error.category != ErrorCategory.VALIDATION:
        raise ValueError("Field errors must use a validation code")
    adapter = TypeAdapter(route.response_model) if route.response_model is not None else None
    asynchronous = inspect.iscoroutinefunction(route.action) or inspect.iscoroutinefunction(type(route.action).__call__)

    def parse(data: RequestData, caller: Caller) -> JsonInput:
        return data.parse(
            path_model=route.path_model,
            query_model=route.query_model,
            body_model=route.body_model,
            required=route.body_required,
            agent=caller.agent,
            field_error=route.field_error,
        )

    def work(data: RequestData, caller: Caller, request_id: str) -> tuple[int, bytes]:
        # Cancellation of the HTTP waiter cannot release this worker's storage.
        with bind(runtime, route.scope, caller, request_id) as context:
            result = route.action(context, parse(data, caller))
            if inspect.isawaitable(result):
                if inspect.iscoroutine(result):
                    result.close()
                raise internal_error("sync_handler_returned_awaitable")
            return encode_result(result, adapter, route.status, request_id)

    async def dispatch(request: web.Request, caller: Caller, request_id: str) -> web.Response:
        data = RequestData(dict(request.match_info), tuple(request.query.items()), await read_json_body(request, route.body_limit))
        if asynchronous:
            with bind(runtime, route.scope, caller, request_id) as context:
                call = await asyncio.to_thread(parse, data, caller)
                result = route.action(context, call)
                if not inspect.isawaitable(result):
                    raise TypeError("Async endpoint returned a non-awaitable")
                value = await result
                encoded = await run_blocking(partial(encode_result, value, adapter, route.status, request_id), source="http")
        else:
            encoded = await run_blocking(partial(work, data, caller, request_id), source="http")
        return json_response(*encoded)

    return dispatch


def _handler(runtime: Runtime, route: Route):
    if route.target == BrowserTarget.STORAGE and route.scope != Scope.STORAGE:
        raise ValueError("Storage identity requires a storage binding")
    dispatch = _json_handler(runtime, route) if isinstance(route, JsonRoute) else None
    name = re.sub(r"[^a-z0-9]+", "_", (route.method + route.path).lower()).strip("_")
    models = (route.path_model, route.query_model, route.body_model) if isinstance(route, JsonRoute) else ()
    public_fields = frozenset(key for model in models if model is not None for key in model.model_fields)

    async def handle(request: web.Request) -> web.StreamResponse:
        with runtime.operation() as admitted:
            if not admitted:
                raise web.HTTPServiceUnavailable(headers={"Cache-Control": "no-store"})
            return await serve(request)

    async def serve(request: web.Request) -> web.StreamResponse:
        background = route.poll or (route.method == "GET" and "X-AstroPhoto-Background" in request.headers)
        log = RequestLog(request.method, name, background, runtime.logging)
        headers = {"X-Request-ID": log.request_id, "Cache-Control": "no-store"}
        native = NativeResponse(headers)
        with log.context(request.headers.get("traceparent", "")):
            try:
                caller = authorize(
                    request,
                    route.policy,
                    trusted_local=runtime.trusted_local,
                    runtime_id=runtime.runtime_id,
                    caller=route.caller,
                    target=route.target,
                )
                if caller.echo_runtime:
                    headers[RUNTIME_HEADER] = runtime.runtime_id
                if isinstance(route, NativeRoute):
                    with bind(runtime, route.scope, caller, log.request_id) as context:
                        response = await route.action(request, context, native)
                else:
                    assert dispatch is not None
                    response = await dispatch(request, caller, log.request_id)
                log.status = response.status
                if not response.prepared and native.stream is None:
                    if response.status == 403:
                        headers.pop(RUNTIME_HEADER, None)
                    response.headers.update(headers)
                return response
            except asyncio.CancelledError:
                log.cancelled = True
                raise
            except Exception as exc:
                invalid_status = route.invalid_status if isinstance(route, JsonRoute) else 422
                if isinstance(exc, web.HTTPClientError):
                    log.error = invalid("request", "http_error")
                    invalid_status = exc.status
                else:
                    log.error = request_failure(exc)
                if native.stream is not None and native.stream.prepared:
                    # A second HTTP response cannot replace bytes already on the wire.
                    log.status = native.stream.status
                    native.stream.force_close()
                    if request.transport is not None:
                        request.transport.close()
                    return native.stream
                response = error_response(
                    log.error,
                    log.request_id,
                    invalid_status=invalid_status,
                    native=isinstance(route, NativeRoute),
                    public_fields=public_fields,
                )
                log.status = response.status
                if response.status != 403 and RUNTIME_HEADER in headers:
                    response.headers[RUNTIME_HEADER] = runtime.runtime_id
                return response
            finally:
                await log.finish()

    handle.astrophoto_http_runtime = runtime
    return handle


def register_routes(table: web.RouteTableDef, runtime: Runtime, routes: Sequence[Route]) -> Runtime:
    """Preflight the complete batch. The host alone adds the /api alias."""
    owned = set()
    previous = None
    registered = set()
    validator = web.UrlDispatcher()
    for existing in table:
        if not isinstance(existing, web.RouteDef):
            continue
        owner = getattr(existing.handler, "astrophoto_http_runtime", None)
        if owner is not None:
            if previous is not None and owner is not previous:
                raise RuntimeError("Conflicting AstroPhoto runtimes")
            previous = owner
            registered.add((existing.method, existing.path))
        pattern = re.sub(r"\{\w+\}", "{}", existing.path)
        owned.add((existing.method, pattern))
        if pattern.startswith("/api" + BASE + "/"):
            owned.add((existing.method, pattern.removeprefix("/api")))
    if previous is not None:
        if len(registered) != len(routes) or registered != {(r.method, BASE + r.path) for r in routes}:
            raise RuntimeError("The registered AstroPhoto route set differs")
        return previous

    pending = []
    for route in routes:
        if (
            not route.path.startswith("/")
            or "//" in route.path
            or set(route.path.split("/")) & {".", ".."}
            or route.method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}
        ):
            raise ValueError("Expected an HTTP method and relative route path")
        path = BASE + route.path
        pattern = re.sub(r"\{\w+\}", "{}", path)
        key = (route.method, pattern)
        if key in owned or ("*", pattern) in owned or (route.method == "GET" and ("HEAD", pattern) in owned):
            raise RuntimeError(f"Another handler already owns {path}")
        owned.add(key)
        pending.append((route.method, path, _handler(runtime, route)))
    # Place literal project routes before dynamic catalog resources.
    pending.sort(key=lambda entry: tuple("{" in part for part in entry[1].split("/")))
    for method, path, handler in pending:
        validator.add_route(method, path, handler)
    for method, path, handler in pending:
        table.route(method, path)(handler)
    return runtime
