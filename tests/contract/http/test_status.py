"""Check status snapshots, storage health, permissions, and MCP controls."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import pytest
from filelock import FileLock
from tests.support.http import create_route_test_client
from tests.support.probe import IsolatedProbeService, ProbeRecordOutput

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import (
    INSTANCE_IDENTIFIER_HEADER,
    RUNTIME_IDENTIFIER_HEADER,
    BrowserTargetKind,
    RequestAccessPolicy,
)
from astrophoto.api.router import HTTP_API_BASE_PATH, JsonHttpRouteDefinition
from astrophoto.api.routes.status import (
    build_application_status,
    build_mcp_routes,
    build_status_route,
)
from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.schemas.schema_models import EmptyInputModel
from astrophoto.schemas.status import (
    McpClientActivityRecord,
    McpListenerDetailsResponse,
    McpListenerStartupError,
    McpListenerStatus,
)

LOCAL_REQUEST_HEADERS = {"X-AstroPhoto-Local": "1"}


def _create_status_application(temporary_home_path, *, is_trusted_local_host=True):
    """Build one status-test application with an isolated probe service factory."""
    return AstroPhotoApplication(
        RuntimeAppSettings(library_root_path=temporary_home_path),
        is_trusted_local_host=is_trusted_local_host,
        library_services_factory=IsolatedProbeService,
    )


def _build_storage_record_routes():
    """Build GET and PATCH record routes bound to live library storage."""

    def read_storage_record(http_request_context, validated_http_input):
        """Read the current record value from the active storage binding."""
        return http_request_context.active_storage_binding.active_library_services.read_probe_record()

    def write_storage_record(http_request_context, validated_http_input):
        """Write the updated record value through the active storage binding."""
        return http_request_context.active_storage_binding.active_library_services.update_probe_record("updated", 1)

    return [
        JsonHttpRouteDefinition(
            http_method_name=http_method_name,
            route_path_template="/record",
            request_access_policy=RequestAccessPolicy.LOCAL,
            browser_target_kind=BrowserTargetKind.STORAGE,
            storage_request_scope=RequestStorageScope.STORAGE,
            route_action_callback=route_action_callback,
            response_output_model=ProbeRecordOutput,
            body_input_model=(EmptyInputModel if http_method_name == "PATCH" else None),
        )
        for http_method_name, route_action_callback in (
            ("GET", read_storage_record),
            ("PATCH", write_storage_record),
        )
    ]


@asynccontextmanager
async def _open_status_http_client(bound_application_instance, *http_route_definitions):
    """Start an application and yield its status-aware HTTP test client.

    Args:
        bound_application_instance: Application to start and eventually close.
        *http_route_definitions: Additional storage routes exposed beside status.

    Yields:
        Started HTTP test client sharing the application runtime.
    """
    await bound_application_instance.start_application_lifecycle()
    try:
        async with create_route_test_client(
            build_status_route(bound_application_instance),
            *http_route_definitions,
            application_runtime_context=bound_application_instance.application_runtime_context,
        ) as http_test_client:
            yield http_test_client
    finally:
        await bound_application_instance.close_application_lifecycle()


async def _check_http_response(http_response_message, expected_status_code, expected_error_code=None):
    """Assert response status, correlation, cache, and optional error code.

    Args:
        http_response_message: aiohttp response object to inspect.
        expected_status_code: Required HTTP status code.
        expected_error_code: Optional required application error code.

    Returns:
        Decoded JSON body after request ID correlation has been verified.
    """
    assert http_response_message.status == expected_status_code
    assert http_response_message.headers["Cache-Control"] == "no-store"
    decoded_response_body = await http_response_message.json()
    assert decoded_response_body.pop("request_id") == http_response_message.headers["X-Request-ID"]
    if expected_error_code:
        assert decoded_response_body["error"]["code"] == expected_error_code
    return decoded_response_body


def test_live_status_and_degraded_storage(tmp_path):
    """Report ready, degraded, unavailable, and damaged storage status safely."""

    async def verify_live_and_degraded_status():
        """Check readiness, lock contention and rejection of a damaged identity."""
        bound_application_instance = _create_status_application(tmp_path)
        async with _open_status_http_client(bound_application_instance) as http_test_client:
            initial_status_payload = await _check_http_response(
                await http_test_client.get(
                    HTTP_API_BASE_PATH + "/status",
                    headers=LOCAL_REQUEST_HEADERS,
                ),
                200,
            )
            assert initial_status_payload == {
                "runtime_id": bound_application_instance.application_runtime_context.application_runtime_identifier,
                "status": "ready",
                "capabilities": {},
                "mcp": {"status": "stopped"},
                "storage": {
                    "status": "ready",
                    "instance_id": bound_application_instance.library_storage_manager.library_instance_identifier,
                },
            }
            assert (
                await http_test_client.get(
                    HTTP_API_BASE_PATH + "/mcp",
                    headers=LOCAL_REQUEST_HEADERS,
                )
            ).status == 404
            assert (
                await http_test_client.post(
                    HTTP_API_BASE_PATH + "/mcp/retry",
                    headers=LOCAL_REQUEST_HEADERS,
                    json={},
                )
            ).status == 404
            await _check_http_response(
                await http_test_client.get(
                    HTTP_API_BASE_PATH + "/status",
                    headers=LOCAL_REQUEST_HEADERS,
                    json={},
                ),
                422,
                "INVALID_REQUEST",
            )
        with FileLock(
            bound_application_instance.library_storage_manager.library_storage_layout.library_lock_path,
            timeout=0,
        ):
            unavailable_application_instance = _create_status_application(tmp_path)
            async with _open_status_http_client(
                unavailable_application_instance,
                *_build_storage_record_routes(),
            ) as http_test_client:
                degraded_status_payload = await _check_http_response(
                    await http_test_client.get(
                        HTTP_API_BASE_PATH + "/status",
                        headers=LOCAL_REQUEST_HEADERS,
                    ),
                    200,
                )
                assert degraded_status_payload["status"] == "degraded"
                assert degraded_status_payload["storage"] == {
                    "status": "unavailable",
                    "instance_id": None,
                    "reason_code": "storage_in_use",
                }
                degraded_request_headers = {
                    **LOCAL_REQUEST_HEADERS,
                    RUNTIME_IDENTIFIER_HEADER: degraded_status_payload["runtime_id"],
                    INSTANCE_IDENTIFIER_HEADER: initial_status_payload["storage"]["instance_id"],
                }
                await _check_http_response(
                    await http_test_client.get(
                        HTTP_API_BASE_PATH + "/record",
                        headers=degraded_request_headers,
                    ),
                    503,
                    "STORAGE_NOT_OPEN",
                )
        (tmp_path / "database/identity.json").write_text("private-root", encoding="utf-8")
        async with _open_status_http_client(_create_status_application(tmp_path)) as http_test_client:
            damaged_status_payload = await _check_http_response(
                await http_test_client.get(
                    HTTP_API_BASE_PATH + "/status",
                    headers=LOCAL_REQUEST_HEADERS,
                ),
                200,
            )
            assert damaged_status_payload["storage"] == {
                "status": "unavailable",
                "instance_id": None,
            }
            assert str(tmp_path) not in str(damaged_status_payload)

    asyncio.run(verify_live_and_degraded_status())


@pytest.mark.usefixtures("runtime_without_database")
def test_permissions_precede_identity_and_body(tmp_path):
    """Apply permissions before identity and body validation."""

    async def verify_permissions_before_identity_and_body():
        """Reject denied callers before identity or body errors are reported."""
        for is_trusted_local_host in (True, False):
            bound_application_instance = AstroPhotoApplication(
                RuntimeAppSettings(library_root_path=tmp_path),
                is_trusted_local_host=is_trusted_local_host,
            )
            async with _open_status_http_client(
                bound_application_instance,
                *_build_storage_record_routes(),
            ) as http_test_client:
                denied_header_variants = [
                    {},
                    {
                        **LOCAL_REQUEST_HEADERS,
                        "Origin": "https://example.org",
                    },
                    {
                        **LOCAL_REQUEST_HEADERS,
                        "X-AstroPhoto-Agent": "1",
                    },
                    {
                        **LOCAL_REQUEST_HEADERS,
                        "X-Forwarded-For": "127.0.0.1",
                    },
                    list(LOCAL_REQUEST_HEADERS.items()) * 2,
                ]
                if not is_trusted_local_host:
                    denied_header_variants.append(LOCAL_REQUEST_HEADERS)
                for request_header_values in denied_header_variants:
                    denied_http_response = await http_test_client.patch(
                        HTTP_API_BASE_PATH + "/record",
                        headers=request_header_values,
                        data="invalid",
                    )
                    permission_error_payload = await _check_http_response(
                        denied_http_response,
                        403,
                        "UNAUTHORIZED_STORAGE_OPERATION",
                    )
                    assert RUNTIME_IDENTIFIER_HEADER not in denied_http_response.headers
                    for sensitive_value_text in (
                        str(tmp_path),
                        bound_application_instance.application_runtime_context.application_runtime_identifier,
                        bound_application_instance.library_storage_manager.library_instance_identifier,
                        "Traceback",
                    ):
                        assert sensitive_value_text not in str(permission_error_payload)
                await _check_http_response(
                    await http_test_client.get(HTTP_API_BASE_PATH + "/status"),
                    403,
                    "UNAUTHORIZED_STORAGE_OPERATION",
                )

    asyncio.run(verify_permissions_before_identity_and_body())


def test_real_read_write_headers_and_two_databases(tmp_path):
    """Keep runtime and storage identity independent across two databases."""

    async def verify_storage_identity_headers_and_two_databases():
        """Exercise record reads, writes, and identity mismatch stages."""
        original_database_application = _create_status_application(tmp_path / "a")
        async with _open_status_http_client(original_database_application):
            old_request_headers = {
                **LOCAL_REQUEST_HEADERS,
                RUNTIME_IDENTIFIER_HEADER: original_database_application.application_runtime_context.application_runtime_identifier,
                INSTANCE_IDENTIFIER_HEADER: original_database_application.library_storage_manager.library_instance_identifier,
            }
        for database_directory_name in ("a", "b"):
            bound_application_instance = _create_status_application(tmp_path / database_directory_name)
            async with _open_status_http_client(
                bound_application_instance,
                *_build_storage_record_routes(),
            ) as http_test_client:
                current_request_headers = {
                    **LOCAL_REQUEST_HEADERS,
                    RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                    INSTANCE_IDENTIFIER_HEADER: bound_application_instance.library_storage_manager.library_instance_identifier,
                }
                for request_http_method_name in ("GET", "PATCH"):

                    async def check_record_rejection(
                        request_header_values,
                        expected_status_code,
                        http_method_name=request_http_method_name,
                    ):
                        """Assert one record request rejection and return its body.

                        Args:
                            request_header_values: Headers sent with the record request.
                            expected_status_code: Required rejection status code.
                            http_method_name: HTTP method under test.

                        Returns:
                            Decoded error response body after safe projection checks.
                        """
                        record_http_response = await http_test_client.request(
                            http_method_name,
                            HTTP_API_BASE_PATH + "/record",
                            headers=request_header_values,
                        )
                        return await _check_http_response(
                            record_http_response,
                            expected_status_code,
                            "INVALID_REQUEST" if expected_status_code == 422 else "TARGET_INSTANCE_MISMATCH",
                        )

                    for identity_header_name in (
                        RUNTIME_IDENTIFIER_HEADER,
                        INSTANCE_IDENTIFIER_HEADER,
                    ):
                        filtered_request_headers = dict(current_request_headers)
                        filtered_request_headers.pop(identity_header_name)
                        await check_record_rejection(filtered_request_headers, 422)
                        await check_record_rejection(
                            [
                                *current_request_headers.items(),
                                (
                                    identity_header_name,
                                    current_request_headers[identity_header_name],
                                ),
                            ],
                            409,
                        )
                        await check_record_rejection(
                            {
                                **current_request_headers,
                                identity_header_name: "",
                            },
                            409,
                        )
                    old_target_response = await check_record_rejection(old_request_headers, 409)
                    assert old_target_response["error"]["stage"] == "check_runtime"
                    if database_directory_name == "b":
                        instance_mismatch_response = await check_record_rejection(
                            {
                                **current_request_headers,
                                INSTANCE_IDENTIFIER_HEADER: old_request_headers[INSTANCE_IDENTIFIER_HEADER],
                            },
                            409,
                        )
                        assert instance_mismatch_response["error"]["stage"] == "check_instance"
                read_record_response = await _check_http_response(
                    await http_test_client.get(
                        HTTP_API_BASE_PATH + "/record",
                        headers=current_request_headers,
                    ),
                    200,
                )
                assert read_record_response["row_version"] == 1
                if database_directory_name == "b":
                    written_record_response = await _check_http_response(
                        await http_test_client.patch(
                            HTTP_API_BASE_PATH + "/record",
                            headers=current_request_headers,
                            json={},
                        ),
                        200,
                    )
                    assert written_record_response["row_version"] == 2
        for (
            database_directory_name,
            stored_probe_state,
        ) in (("a", "before"), ("b", "updated")):
            reopened_status_application = _create_status_application(tmp_path / database_directory_name)
            async with _open_status_http_client(reopened_status_application):
                with reopened_status_application.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                    assert active_storage_binding.active_library_services.read_probe_record().current_probe_text == stored_probe_state

    asyncio.run(verify_storage_identity_headers_and_two_databases())


@pytest.mark.usefixtures("runtime_without_database")
def test_injected_mcp_contract_only(tmp_path):
    """Expose MCP detail and retry routes only when a listener is injected."""

    async def verify_injected_mcp_route_contract():
        """Exercise MCP permission, body, retry, and status projection rules."""
        bound_application_instance = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
        )
        await bound_application_instance.start_application_lifecycle()
        is_listener_running = False
        listener_retry_count = 0

        def read_mcp_status_summary():
            """Return a running or failed MCP summary for the injected listener."""
            return (
                McpListenerStatus(listener_lifecycle_status="running")
                if is_listener_running
                else McpListenerStatus(
                    listener_lifecycle_status="failed",
                    listener_reason_code="port_in_use",
                )
            )

        def read_mcp_detail_status():
            """Return MCP listener details matching the current simulated state."""
            return McpListenerDetailsResponse(
                listener_lifecycle_status=read_mcp_status_summary().listener_lifecycle_status,
                listener_transport_protocol="streamable_http",
                listener_service_url=(
                    "http://127.0.0.1:8766/mcp" if is_listener_running else None
                ),
                recent_client_activities=[
                    McpClientActivityRecord(
                        client_display_name="Codex",
                        recent_activity_timestamp=datetime(2026, 1, 1, tzinfo=UTC),
                        is_client_active=True,
                    )
                ]
                if is_listener_running
                else [],
                listener_startup_error=(
                    None
                    if is_listener_running
                    else McpListenerStartupError(
                        listener_error_code="PORT_IN_USE",
                        mcp_listener_port=8765,
                    )
                ),
            )

        async def retry_injected_listener():
            """Count one simulated retry and return the current status snapshot."""
            nonlocal listener_retry_count
            listener_retry_count += 1
            return build_application_status(
                bound_application_instance,
                read_mcp_status_summary(),
            )

        authorized_request_headers = {
            **LOCAL_REQUEST_HEADERS,
            RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
        }
        browser_request_headers = {
            **authorized_request_headers,
            "Sec-Fetch-Site": "same-origin",
        }
        try:
            async with create_route_test_client(
                build_status_route(
                    bound_application_instance,
                    read_mcp_status_summary,
                ),
                *build_mcp_routes(
                    read_mcp_detail_status,
                    retry_injected_listener,
                ),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:
                mcp_route_base_path = HTTP_API_BASE_PATH + "/mcp"
                await _check_http_response(
                    await http_test_client.get(mcp_route_base_path),
                    403,
                    "UNAUTHORIZED_STORAGE_OPERATION",
                )
                await _check_http_response(
                    await http_test_client.get(
                        mcp_route_base_path,
                        headers=LOCAL_REQUEST_HEADERS,
                    ),
                    422,
                    "INVALID_REQUEST",
                )
                await _check_http_response(
                    await http_test_client.get(
                        mcp_route_base_path,
                        headers={
                            **authorized_request_headers,
                            RUNTIME_IDENTIFIER_HEADER: "old",
                        },
                    ),
                    409,
                    "TARGET_INSTANCE_MISMATCH",
                )
                await _check_http_response(
                    await http_test_client.post(
                        mcp_route_base_path + "/retry",
                        headers=authorized_request_headers,
                        json={},
                    ),
                    403,
                    "UNAUTHORIZED_STORAGE_OPERATION",
                )
                await _check_http_response(
                    await http_test_client.post(
                        mcp_route_base_path + "/retry",
                        headers={
                            **browser_request_headers,
                            "Origin": "https://example.org",
                        },
                        json={},
                    ),
                    403,
                    "UNAUTHORIZED_STORAGE_OPERATION",
                )
                await _check_http_response(
                    await http_test_client.post(
                        mcp_route_base_path + "/retry",
                        headers={
                            **LOCAL_REQUEST_HEADERS,
                            "Sec-Fetch-Site": "same-origin",
                        },
                        json={},
                    ),
                    422,
                    "INVALID_REQUEST",
                )
                for invalid_body_bytes in (
                    b"",
                    b'{"unknown":1}',
                    b"[]",
                ):
                    await _check_http_response(
                        await http_test_client.post(
                            mcp_route_base_path + "/retry",
                            headers={
                                **browser_request_headers,
                                "Content-Type": "application/json",
                            },
                            data=invalid_body_bytes,
                        ),
                        422,
                        "INVALID_REQUEST",
                    )
                assert listener_retry_count == 0
                for is_listener_running in (False, True):
                    retry_receipt_payload = await _check_http_response(
                        await http_test_client.post(
                            mcp_route_base_path + "/retry",
                            headers=browser_request_headers,
                            json={},
                        ),
                        200,
                    )
                    assert retry_receipt_payload == await _check_http_response(
                        await http_test_client.get(
                            HTTP_API_BASE_PATH + "/status",
                            headers=LOCAL_REQUEST_HEADERS,
                        ),
                        200,
                    )
                    assert retry_receipt_payload["status"] == ("ready" if is_listener_running else "degraded")
                    assert retry_receipt_payload["mcp"] == read_mcp_status_summary().model_dump(
                        mode="json",
                        by_alias=True,
                        exclude_unset=True,
                    )
                    assert await _check_http_response(
                        await http_test_client.get(
                            mcp_route_base_path,
                            headers=authorized_request_headers,
                        ),
                        200,
                    ) == read_mcp_detail_status().model_dump(
                        mode="json",
                        by_alias=True,
                        exclude_unset=True,
                    )
                assert listener_retry_count == 2
        finally:
            await bound_application_instance.close_application_lifecycle()

    asyncio.run(verify_injected_mcp_route_contract())


@pytest.mark.usefixtures("runtime_without_database")
def test_starting_and_closed_snapshots_and_idle_listener(tmp_path, monkeypatch):
    """Expose starting and closed storage snapshots and an idle MCP listener."""

    async def verify_starting_closed_and_idle_snapshots():
        """Read status and idle MCP details across simulated storage states."""
        bound_application_instance = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
        )
        await bound_application_instance.start_application_lifecycle()
        storage_lifecycle_state = "opening"
        monkeypatch.setattr(
            bound_application_instance.library_storage_manager,
            "read_library_storage_snapshot",
            lambda: (storage_lifecycle_state, None, None),
        )

        def read_mcp_status_summary():
            """Return starting or running MCP status for the simulated state."""
            return McpListenerStatus(
                listener_lifecycle_status=(
                    "starting" if storage_lifecycle_state == "opening" else "running"
                )
            )

        def read_mcp_detail_status():
            """Return idle running MCP details for the status route fixture."""
            return McpListenerDetailsResponse(
                listener_lifecycle_status="running",
                listener_transport_protocol="streamable_http",
                listener_service_url="http://127.0.0.1:8766/mcp",
                recent_client_activities=[],
                listener_startup_error=None,
            )

        async def raise_on_unexpected_listener_retry():
            """Reject a retry call on this read-only status snapshot fixture."""
            raise AssertionError("Read-only snapshot")

        try:
            async with create_route_test_client(
                build_status_route(
                    bound_application_instance,
                    read_mcp_status_summary,
                ),
                *build_mcp_routes(
                    read_mcp_detail_status,
                    raise_on_unexpected_listener_retry,
                ),
                application_runtime_context=bound_application_instance.application_runtime_context,
            ) as http_test_client:
                for (
                    storage_lifecycle_state,
                    expected_overall_status,
                ) in (("opening", "starting"), ("closed", "degraded")):
                    application_status_payload = await _check_http_response(
                        await http_test_client.get(
                            HTTP_API_BASE_PATH + "/status",
                            headers=LOCAL_REQUEST_HEADERS,
                        ),
                        200,
                    )
                    assert application_status_payload["storage"] == {
                        "status": storage_lifecycle_state,
                        "instance_id": None,
                    }
                    assert application_status_payload["status"] == expected_overall_status
                mcp_details_response = await _check_http_response(
                    await http_test_client.get(
                        HTTP_API_BASE_PATH + "/mcp",
                        headers={
                            **LOCAL_REQUEST_HEADERS,
                            RUNTIME_IDENTIFIER_HEADER: bound_application_instance.application_runtime_context.application_runtime_identifier,
                        },
                    ),
                    200,
                )
                assert mcp_details_response["recent_clients"] == []
                assert mcp_details_response["error"] is None
                assert mcp_details_response["url"] == "http://127.0.0.1:8766/mcp"
        finally:
            await bound_application_instance.close_application_lifecycle()

    asyncio.run(verify_starting_closed_and_idle_snapshots())
