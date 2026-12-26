"""Build AstroPhoto handlers without changing the host application or its middleware."""

import asyncio
import inspect
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from functools import partial
from types import UnionType

from aiohttp import web
from pydantic import TypeAdapter

from ..core.concurrency import run_blocking_work
from ..core.constants import DEFAULT_JSON_LIMIT_BYTES, HTTP_API_VERSION
from ..runtime import ApplicationRuntimeContext
from ..schemas.schema_models import ProtocolInputModel, ProtocolOutputModel, ProtocolQueryModel, collect_declared_public_field_names
from .dependencies import (
    HttpRequestContext,
    RequestStorageScope,
    bind_request_storage_scope,
)
from .errors import build_error_response, build_internal_error, classify_request_failure
from .middleware.logging import HttpRequestLog
from .middleware.security import (
    RUNTIME_IDENTIFIER_HEADER,
    BrowserTargetKind,
    CallerAccessKind,
    RequestAccessPolicy,
    RequestCallerIdentity,
    check_http_request_access,
)
from .request import (
    HttpRequestData,
    ValidatedHttpInput,
    build_invalid_request_error,
    read_json_body,
)
from .response import ResponseStatusSelector, build_json_response, encode_json_result

HTTP_API_BASE_PATH = f"/astrophoto/v{HTTP_API_VERSION}"
_ROUTE_PARAMETER_PATTERN = re.compile(r"\{\w+\}")


@dataclass(frozen=True, slots=True, kw_only=True)
class JsonHttpRouteDefinition:
    """Declare one validated JSON HTTP route handled through native storage contexts."""

    http_method_name: str
    route_path_template: str
    route_action_callback: Callable[[HttpRequestContext, ValidatedHttpInput], object]
    request_access_policy: RequestAccessPolicy
    response_output_model: type[ProtocolOutputModel] | UnionType | None
    browser_target_kind: BrowserTargetKind | None = None
    storage_request_scope: RequestStorageScope = RequestStorageScope.STORAGE
    caller_access_kind: CallerAccessKind | None = None
    success_status_code: ResponseStatusSelector = 200
    path_input_model: type[ProtocolInputModel] | None = None
    query_input_model: type[ProtocolQueryModel] | None = None
    body_input_model: type[ProtocolInputModel] | None = None
    is_body_required: bool = False
    maximum_body_byte_count: int = DEFAULT_JSON_LIMIT_BYTES
    is_poll_request: bool = False


library_media_route_factory = partial(
    JsonHttpRouteDefinition,
    request_access_policy=RequestAccessPolicy.LIBRARY,
    browser_target_kind=BrowserTargetKind.STORAGE,
    storage_request_scope=RequestStorageScope.STORAGE,
)


@dataclass(slots=True)
class NativeHttpResponse:
    """Attach correlation headers before a stream or WebSocket starts sending."""

    correlation_response_headers: dict[str, str]
    prepared_stream_response: web.StreamResponse | None = None

    async def prepare_stream_response(
        self,
        incoming_http_request: web.Request,
        http_stream_response: web.StreamResponse,
    ) -> None:
        """Apply correlation headers, record the stream, and prepare response headers.

        Args:
            incoming_http_request: Current aiohttp request receiving the response.
            http_stream_response: Stream or WebSocket response about to start.
        """
        if http_stream_response.status == 403:
            self.correlation_response_headers.pop(RUNTIME_IDENTIFIER_HEADER, None)
        http_stream_response.headers.update(self.correlation_response_headers)
        self.prepared_stream_response = http_stream_response
        await http_stream_response.prepare(incoming_http_request)


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeHttpRouteDefinition:
    """Declare one streaming HTTP route whose action owns response preparation."""

    http_method_name: str
    route_path_template: str
    route_action_callback: Callable[
        [web.Request, HttpRequestContext, NativeHttpResponse],
        Awaitable[web.StreamResponse],
    ]
    request_access_policy: RequestAccessPolicy
    storage_request_scope: RequestStorageScope = RequestStorageScope.RUNTIME
    browser_target_kind: BrowserTargetKind | None = None
    caller_access_kind: CallerAccessKind | None = None
    is_poll_request: bool = False
    path_input_model: type[ProtocolInputModel] | None = None
    query_input_model: type[ProtocolQueryModel] | None = None
    body_input_model: type[ProtocolInputModel] | None = None


type HttpRouteDefinition = JsonHttpRouteDefinition | NativeHttpRouteDefinition


def _build_json_route_handler(
    application_runtime_context: ApplicationRuntimeContext,
    http_route_definition: JsonHttpRouteDefinition,
):
    """Build the request dispatcher for one JSON HTTP route declaration.

    Args:
        application_runtime_context: Runtime dependencies used for storage binding.
        http_route_definition: JSON route declaration whose action is dispatched.
    """
    if (http_route_definition.success_status_code == 204) != (http_route_definition.response_output_model is None):
        raise ValueError("Only 204 routes omit the response model")
    if http_route_definition.maximum_body_byte_count < 0 or (
        http_route_definition.is_body_required and http_route_definition.body_input_model is None
    ):
        raise ValueError("Invalid JSON body declaration")
    response_model_adapter = (
        TypeAdapter(http_route_definition.response_output_model) if http_route_definition.response_output_model is not None else None
    )
    is_async_action = inspect.iscoroutinefunction(http_route_definition.route_action_callback) or inspect.iscoroutinefunction(
        type(http_route_definition.route_action_callback).__call__
    )

    def parse_request_data(http_request_data: HttpRequestData) -> ValidatedHttpInput:
        """Validate detached request inputs for the declared JSON route."""
        return http_request_data.parse_request_input(
            path_input_model=http_route_definition.path_input_model,
            query_input_model=http_route_definition.query_input_model,
            body_input_model=http_route_definition.body_input_model,
            is_body_required=http_route_definition.is_body_required,
        )

    def run_json_action(
        http_request_data: HttpRequestData,
        request_caller_identity: RequestCallerIdentity,
        request_correlation_id: str,
    ) -> tuple[int, bytes]:
        """Run one synchronous JSON action inside its bound storage scope.

        Args:
            http_request_data: Detached raw HTTP inputs for this request.
            request_caller_identity: Authorized caller identity for this request.
            request_correlation_id: Request identifier used for response encoding.
        """
        # Cancellation of the HTTP waiter cannot release this worker's storage.
        with bind_request_storage_scope(
            application_runtime_context,
            http_route_definition.storage_request_scope,
            request_caller_identity,
            request_correlation_id,
        ) as http_request_context:
            route_action_result = http_route_definition.route_action_callback(http_request_context, parse_request_data(http_request_data))
            if inspect.isawaitable(route_action_result):
                if inspect.iscoroutine(route_action_result):
                    route_action_result.close()
                raise build_internal_error("sync_handler_returned_awaitable")
            return encode_json_result(
                route_action_result,
                response_model_adapter,
                http_route_definition.success_status_code,
                request_correlation_id,
            )

    async def dispatch_json_request(
        incoming_http_request: web.Request,
        request_caller_identity: RequestCallerIdentity,
        request_correlation_id: str,
    ) -> web.Response:
        """Dispatch one JSON HTTP request and build its encoded response.

        Args:
            incoming_http_request: Incoming aiohttp request carrying bounded JSON.
            request_caller_identity: Authorized caller identity for this request.
            request_correlation_id: Request identifier appended to response JSON.
        """
        http_request_data = HttpRequestData(
            dict(incoming_http_request.match_info),
            tuple(incoming_http_request.query.items()),
            await read_json_body(
                incoming_http_request,
                http_route_definition.maximum_body_byte_count,
            ),
        )
        if is_async_action:
            with bind_request_storage_scope(
                application_runtime_context,
                http_route_definition.storage_request_scope,
                request_caller_identity,
                request_correlation_id,
            ) as http_request_context:
                validated_http_input = await asyncio.to_thread(parse_request_data, http_request_data)
                pending_route_action = http_route_definition.route_action_callback(http_request_context, validated_http_input)
                if not inspect.isawaitable(pending_route_action):
                    raise TypeError("Async endpoint returned a non-awaitable")
                route_action_result = await pending_route_action
                encoded_json_response = await run_blocking_work(
                    partial(
                        encode_json_result,
                        route_action_result,
                        response_model_adapter,
                        http_route_definition.success_status_code,
                        request_correlation_id,
                    ),
                    worker_event_source="http",
                )
        else:
            encoded_json_response = await run_blocking_work(
                partial(
                    run_json_action,
                    http_request_data,
                    request_caller_identity,
                    request_correlation_id,
                ),
                worker_event_source="http",
            )
        return build_json_response(*encoded_json_response)

    return dispatch_json_request


def _build_route_handler(
    application_runtime_context: ApplicationRuntimeContext,
    http_route_definition: HttpRouteDefinition,
):
    """Build one aiohttp handler with authorization, leases, and request logging.

    Args:
        application_runtime_context: Runtime dependencies used by every request.
        http_route_definition: Route declaration describing policy and action.
    """
    if (
        http_route_definition.browser_target_kind == BrowserTargetKind.STORAGE
        and http_route_definition.storage_request_scope != RequestStorageScope.STORAGE
    ):
        raise ValueError("Storage identity requires a storage binding")
    dispatch_json_request = (
        _build_json_route_handler(application_runtime_context, http_route_definition)
        if isinstance(http_route_definition, JsonHttpRouteDefinition)
        else None
    )
    route_action_name = re.sub(
        r"[^a-z0-9]+",
        "_",
        (http_route_definition.http_method_name + http_route_definition.route_path_template).lower(),
    ).strip("_")
    declared_input_models = (
        http_route_definition.path_input_model,
        http_route_definition.query_input_model,
        http_route_definition.body_input_model,
    )
    allowed_public_fields = frozenset(
        public_field_name
        for input_model_type in declared_input_models
        if input_model_type is not None
        for public_field_name in collect_declared_public_field_names(input_model_type)
    )

    async def dispatch_http_request(incoming_http_request: web.Request) -> web.StreamResponse:
        """Admit one operation and serve the corresponding HTTP request.

        Args:
            incoming_http_request: Incoming aiohttp request to admit and dispatch.
        """
        with application_runtime_context.operation_admission_callback() as is_operation_admitted:
            if not is_operation_admitted:
                raise web.HTTPServiceUnavailable(headers={"Cache-Control": "no-store"})
            return await process_http_request(incoming_http_request)

    async def process_http_request(incoming_http_request: web.Request) -> web.StreamResponse:
        """Authorize, dispatch, and log one admitted HTTP request.

        Args:
            incoming_http_request: Admitted aiohttp request awaiting authorization.
        """
        request_log_record = HttpRequestLog(
            incoming_http_request.method,
            route_action_name,
            http_route_definition.is_poll_request,
            application_runtime_context.runtime_logging_settings,
        )
        correlation_response_headers = {
            "X-Request-ID": request_log_record.request_correlation_id,
            "Cache-Control": "no-store",
        }
        native_http_response = NativeHttpResponse(correlation_response_headers)
        with request_log_record.bind_trace_log_context(incoming_http_request.headers.get("traceparent", "")):
            try:
                authorized_caller_identity = check_http_request_access(
                    incoming_http_request,
                    http_route_definition.request_access_policy,
                    is_trusted_local_host=application_runtime_context.is_trusted_local_host,
                    application_runtime_id=application_runtime_context.application_runtime_identifier,
                    caller_kind_requirement=http_route_definition.caller_access_kind,
                    target_kind_requirement=http_route_definition.browser_target_kind,
                )
                if authorized_caller_identity.should_echo_runtime_identifier:
                    correlation_response_headers[RUNTIME_IDENTIFIER_HEADER] = application_runtime_context.application_runtime_identifier
                if isinstance(http_route_definition, NativeHttpRouteDefinition):
                    with bind_request_storage_scope(
                        application_runtime_context,
                        http_route_definition.storage_request_scope,
                        authorized_caller_identity,
                        request_log_record.request_correlation_id,
                    ) as http_request_context:
                        http_route_response = await http_route_definition.route_action_callback(
                            incoming_http_request,
                            http_request_context,
                            native_http_response,
                        )
                else:
                    assert dispatch_json_request is not None
                    http_route_response = await dispatch_json_request(
                        incoming_http_request,
                        authorized_caller_identity,
                        request_log_record.request_correlation_id,
                    )
                request_log_record.response_http_status = http_route_response.status
                if not http_route_response.prepared and native_http_response.prepared_stream_response is None:
                    if http_route_response.status == 403:
                        correlation_response_headers.pop(RUNTIME_IDENTIFIER_HEADER, None)
                    http_route_response.headers.update(correlation_response_headers)
                return http_route_response
            except asyncio.CancelledError:
                request_log_record.is_request_cancelled = True
                raise
            except Exception as route_failure_error:
                http_client_error = route_failure_error if isinstance(route_failure_error, web.HTTPClientError) else None
                request_log_record.request_failure_error = (
                    build_invalid_request_error("request", "http_error")
                    if http_client_error is not None
                    else classify_request_failure(route_failure_error)
                )
                prepared_stream_response = native_http_response.prepared_stream_response
                if prepared_stream_response is not None and prepared_stream_response.prepared:
                    # A second HTTP response cannot replace bytes already on the wire.
                    request_log_record.response_http_status = prepared_stream_response.status
                    prepared_stream_response.force_close()
                    if incoming_http_request.transport is not None:
                        incoming_http_request.transport.close()
                    return prepared_stream_response
                http_error_response = build_error_response(
                    request_log_record.request_failure_error,
                    request_log_record.request_correlation_id,
                    http_client_error=http_client_error,
                    is_native_route=isinstance(http_route_definition, NativeHttpRouteDefinition),
                    allowed_public_fields=allowed_public_fields,
                )
                request_log_record.response_http_status = http_error_response.status
                if http_error_response.status != 403 and RUNTIME_IDENTIFIER_HEADER in correlation_response_headers:
                    http_error_response.headers[RUNTIME_IDENTIFIER_HEADER] = application_runtime_context.application_runtime_identifier
                return http_error_response
            finally:
                await request_log_record.finish_request_log()

    dispatch_http_request.astrophoto_http_runtime = application_runtime_context
    return dispatch_http_request


def register_http_routes(
    host_route_table: web.RouteTableDef,
    application_runtime_context: ApplicationRuntimeContext,
    http_route_definitions: Sequence[HttpRouteDefinition],
) -> ApplicationRuntimeContext:
    """Preflight and register the complete HTTP route batch.

    Args:
        host_route_table: Host route table receiving the newly registered handlers.
        application_runtime_context: Runtime context that owns this route batch.
        http_route_definitions: Complete route declarations to validate and register.

    Returns:
        Runtime context owning the registered route batch.
    """
    occupied_route_patterns = set()
    previous_runtime_context = None
    registered_astrophoto_routes = set()
    route_validation_dispatcher = web.UrlDispatcher()
    for existing_route_definition in host_route_table:
        if not isinstance(existing_route_definition, web.RouteDef):
            continue
        registered_runtime_owner = getattr(existing_route_definition.handler, "astrophoto_http_runtime", None)
        if registered_runtime_owner is not None:
            if previous_runtime_context is not None and registered_runtime_owner is not previous_runtime_context:
                raise RuntimeError("Conflicting AstroPhoto runtimes")
            previous_runtime_context = registered_runtime_owner
            registered_astrophoto_routes.add((existing_route_definition.method, existing_route_definition.path))
        existing_route_pattern = _ROUTE_PARAMETER_PATTERN.sub("{}", existing_route_definition.path)
        occupied_route_patterns.add((existing_route_definition.method, existing_route_pattern))
        if existing_route_pattern.startswith("/api" + HTTP_API_BASE_PATH + "/"):
            occupied_route_patterns.add(
                (
                    existing_route_definition.method,
                    existing_route_pattern.removeprefix("/api"),
                )
            )
    if previous_runtime_context is not None:
        expected_route_keys = {
            (
                http_route_definition.http_method_name,
                HTTP_API_BASE_PATH + http_route_definition.route_path_template,
            )
            for http_route_definition in http_route_definitions
        }
        if len(registered_astrophoto_routes) != len(http_route_definitions) or registered_astrophoto_routes != expected_route_keys:
            raise RuntimeError("The registered AstroPhoto route set differs")
        return previous_runtime_context

    pending_route_handlers = []
    for http_route_definition in http_route_definitions:
        if (
            not http_route_definition.route_path_template.startswith("/")
            or "//" in http_route_definition.route_path_template
            or set(http_route_definition.route_path_template.split("/")) & {".", ".."}
            or http_route_definition.http_method_name not in {"GET", "POST", "PUT", "PATCH", "DELETE"}
        ):
            raise ValueError("Expected an HTTP method and relative route path")
        registered_route_path = HTTP_API_BASE_PATH + http_route_definition.route_path_template
        registered_route_pattern = _ROUTE_PARAMETER_PATTERN.sub("{}", registered_route_path)
        registered_route_key = (
            http_route_definition.http_method_name,
            registered_route_pattern,
        )
        if (
            registered_route_key in occupied_route_patterns
            or ("*", registered_route_pattern) in occupied_route_patterns
            or (http_route_definition.http_method_name == "GET" and ("HEAD", registered_route_pattern) in occupied_route_patterns)
        ):
            raise RuntimeError(f"Another handler already owns {registered_route_path}")
        occupied_route_patterns.add(registered_route_key)
        pending_route_handlers.append(
            (
                http_route_definition.http_method_name,
                registered_route_path,
                _build_route_handler(application_runtime_context, http_route_definition),
            )
        )
    # Place literal project routes before dynamic catalog resources.
    pending_route_handlers.sort(
        key=lambda pending_route_entry: tuple("{" in route_path_part for route_path_part in pending_route_entry[1].split("/"))
    )
    for (
        http_method_name,
        registered_route_path,
        route_handler_callback,
    ) in pending_route_handlers:
        route_validation_dispatcher.add_route(http_method_name, registered_route_path, route_handler_callback)
    for (
        http_method_name,
        registered_route_path,
        route_handler_callback,
    ) in pending_route_handlers:
        host_route_table.route(http_method_name, registered_route_path)(route_handler_callback)
    return application_runtime_context
