"""Check caller, runtime, and storage identity boundaries on HTTP routes."""

import asyncio
from contextlib import nullcontext

from aiohttp import web
from tests.support.http import AggregateCountResponse, create_route_test_client

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import (
    CallerAccessKind,
    RequestAccessPolicy,
)
from astrophoto.api.router import (
    HTTP_API_BASE_PATH,
    JsonHttpRouteDefinition,
    NativeHttpRouteDefinition,
)
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.runtime import ApplicationRuntimeContext
from astrophoto.storage.library.runtime import LibraryServiceBinding

RUNTIME_IDENTIFIER_HEADER = "X-AstroPhoto-Runtime-ID"
INSTANCE_IDENTIFIER_HEADER = "X-AstroPhoto-Instance-ID"


def test_caller_restrictions_narrow_domain_policies_before_storage_or_body():
    """Apply caller restrictions before storage or JSON body access."""
    storage_lease_acquisitions = []
    recorded_agent_flags = []

    def open_storage_lease():
        """Expose one active storage lease and record its acquisition."""
        storage_lease_acquisitions.append(True)
        return nullcontext(LibraryServiceBinding("instance", object()))

    def record_whether_caller_is_agent(http_request_context, validated_http_input):
        """Record the authenticated caller kind and return one count.

        Args:
            http_request_context: Authorized request context carrying caller identity.
            validated_http_input: Unused validated request input.

        Returns:
            Aggregate count response returned only for an authorized request.
        """
        recorded_agent_flags.append(http_request_context.request_caller_identity.is_agent_caller)
        return AggregateCountResponse(count=1)

    async def verify_caller_policy_narrowing():
        """Exercise allowed and denied caller markers for narrowing policies."""
        agent_request_headers = {"X-AstroPhoto-Agent": "1"}
        local_request_headers = {"X-AstroPhoto-Local": "1"}
        same_origin_headers = {"Sec-Fetch-Site": "same-origin"}
        browser_request_headers = {
            **same_origin_headers,
            **local_request_headers,
        }
        authorization_test_cases = [
            (
                "agent",
                RequestAccessPolicy.LIBRARY,
                CallerAccessKind.AGENT,
                agent_request_headers,
                [
                    browser_request_headers,
                    local_request_headers,
                    same_origin_headers,
                    {},
                ],
                "UNAUTHORIZED_LIBRARY_OPERATION",
            ),
            (
                "browser",
                RequestAccessPolicy.LIBRARY,
                CallerAccessKind.BROWSER,
                browser_request_headers,
                [
                    agent_request_headers,
                    same_origin_headers,
                    local_request_headers,
                    {},
                ],
                "UNAUTHORIZED_LIBRARY_OPERATION",
            ),
            (
                "directory",
                RequestAccessPolicy.STORAGE,
                CallerAccessKind.BROWSER,
                local_request_headers,
                [
                    {},
                    agent_request_headers,
                    {
                        **local_request_headers,
                        **agent_request_headers,
                    },
                ],
                "UNAUTHORIZED_STORAGE_OPERATION",
            ),
            (
                "retry",
                RequestAccessPolicy.MCP_RETRY,
                None,
                same_origin_headers,
                [
                    local_request_headers,
                    agent_request_headers,
                    {},
                ],
                "UNAUTHORIZED_STORAGE_OPERATION",
            ),
        ]
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="POST",
                route_path_template="/" + route_name_text,
                request_access_policy=request_access_policy,
                caller_access_kind=caller_access_kind,
                route_action_callback=record_whether_caller_is_agent,
                response_output_model=AggregateCountResponse,
            )
            for (
                route_name_text,
                request_access_policy,
                caller_access_kind,
                *_,
            ) in authorization_test_cases
        ]
        application_runtime_context = ApplicationRuntimeContext(
            "id",
            True,
            storage_binding_request_callback=open_storage_lease,
        )
        async with create_route_test_client(
            *http_route_definitions,
            application_runtime_context=application_runtime_context,
        ) as http_test_client:
            for (
                route_name_text,
                _,
                _,
                allowed_request_headers,
                denied_request_header_values,
                expected_error_code,
            ) in authorization_test_cases:
                protected_request_path = HTTP_API_BASE_PATH + "/" + route_name_text
                if route_name_text == "retry":
                    denied_request_header_values.append({"Origin": str(http_test_client.make_url("/").origin())})
                denied_request_header_values.append([("X-AstroPhoto-Local", "1")] * 2)
                for request_header_values in denied_request_header_values:
                    before_request_counts = (
                        len(storage_lease_acquisitions),
                        len(recorded_agent_flags),
                    )
                    denied_http_response = await http_test_client.post(
                        protected_request_path,
                        headers=request_header_values,
                        data=b"not JSON",
                    )
                    assert denied_http_response.status == 403
                    assert (await denied_http_response.json())["error"]["code"] == expected_error_code
                    assert (
                        len(storage_lease_acquisitions),
                        len(recorded_agent_flags),
                    ) == before_request_counts
                allowed_http_response = await http_test_client.post(
                    protected_request_path,
                    headers=allowed_request_headers,
                )
                assert allowed_http_response.status == 200
        assert len(storage_lease_acquisitions) == 4
        assert recorded_agent_flags == [True, False, False, False]

    asyncio.run(verify_caller_policy_narrowing())


def test_authorized_request_denied_by_action_never_echoes_runtime():
    """Never echo the runtime identifier when an authorized action returns 403."""

    def raise_library_authorization_error(http_request_context, validated_http_input):
        """Raise a library authorization failure after request authorization."""
        raise AstroPhotoError(ApplicationErrorCode.UNAUTHORIZED_LIBRARY_OPERATION)

    async def build_native_denial_response(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Return a 403 response from a native route action."""
        return web.Response(status=403)

    async def verify_action_denial_hides_runtime_identifier():
        """Check JSON and native 403 responses omit the runtime identifier."""
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/json",
                request_access_policy=RequestAccessPolicy.LOCAL,
                route_action_callback=raise_library_authorization_error,
                response_output_model=AggregateCountResponse,
            ),
            NativeHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/native",
                request_access_policy=RequestAccessPolicy.LOCAL,
                route_action_callback=build_native_denial_response,
            ),
        ]
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            for route_request_suffix in ("json", "native"):
                denied_http_response = await http_test_client.get(
                    HTTP_API_BASE_PATH + "/" + route_request_suffix,
                    headers={RUNTIME_IDENTIFIER_HEADER: "runtime"},
                )
                assert denied_http_response.status == 403
                assert RUNTIME_IDENTIFIER_HEADER not in denied_http_response.headers

    asyncio.run(verify_action_denial_hides_runtime_identifier())


def test_runtime_and_storage_identity_are_independent_and_never_echoed_to_other_origins():
    """Require matching runtime and storage IDs without echoing them to other origins."""
    observed_storage_identifiers = []

    def read_storage_identity(http_request_context, validated_http_input):
        """Record the active storage library identifier for a JSON request.

        Args:
            http_request_context: Request context carrying the active storage binding.
            validated_http_input: Unused validated request input.

        Returns:
            Aggregate count response returned after reading storage identity.
        """
        observed_storage_identifiers.append(http_request_context.active_storage_binding.library_instance_identifier)
        return AggregateCountResponse(count=1)

    async def read_native_storage_identity(
        incoming_http_request,
        http_request_context,
        native_http_response,
    ):
        """Record the active storage identifier for a native request.

        Args:
            incoming_http_request: Incoming aiohttp request for the native route.
            http_request_context: Request context carrying the active storage binding.
            native_http_response: Native response context for the route.

        Returns:
            Empty native HTTP response.
        """
        observed_storage_identifiers.append(http_request_context.active_storage_binding.library_instance_identifier)
        return web.Response()

    async def verify_runtime_and_storage_identity_separation():
        """Compare unbound, mismatched, and valid identity header combinations."""
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/json",
                request_access_policy=RequestAccessPolicy.PUBLIC,
                route_action_callback=read_storage_identity,
                response_output_model=AggregateCountResponse,
            ),
            NativeHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/native",
                storage_request_scope=RequestStorageScope.STORAGE,
                request_access_policy=RequestAccessPolicy.PUBLIC,
                route_action_callback=read_native_storage_identity,
            ),
        ]
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            for route_request_path in (
                HTTP_API_BASE_PATH + "/json",
                HTTP_API_BASE_PATH + "/native",
            ):
                observed_storage_identifiers.clear()
                for request_header_values in [
                    [(RUNTIME_IDENTIFIER_HEADER, "instance")],
                    [(INSTANCE_IDENTIFIER_HEADER, "runtime")],
                    [(RUNTIME_IDENTIFIER_HEADER, "runtime")] * 2,
                    [(INSTANCE_IDENTIFIER_HEADER, "instance")] * 2,
                ]:
                    mismatch_http_response = await http_test_client.get(
                        route_request_path,
                        headers=request_header_values,
                    )
                    assert mismatch_http_response.status == 409
                    assert RUNTIME_IDENTIFIER_HEADER not in mismatch_http_response.headers
                    assert (await mismatch_http_response.json())["error"]["code"] == "TARGET_INSTANCE_MISMATCH"
                assert not observed_storage_identifiers
                unidentified_http_response = await http_test_client.get(route_request_path)
                assert RUNTIME_IDENTIFIER_HEADER not in unidentified_http_response.headers
                remote_host_http_response = await http_test_client.get(
                    route_request_path,
                    headers={
                        RUNTIME_IDENTIFIER_HEADER: "runtime",
                        "Host": "example.org",
                    },
                )
                assert RUNTIME_IDENTIFIER_HEADER not in remote_host_http_response.headers
                bound_http_response = await http_test_client.get(
                    route_request_path,
                    headers={
                        RUNTIME_IDENTIFIER_HEADER: "runtime",
                        INSTANCE_IDENTIFIER_HEADER: "instance",
                    },
                )
                assert bound_http_response.status == 200
                assert bound_http_response.headers[RUNTIME_IDENTIFIER_HEADER] == "runtime"
                assert observed_storage_identifiers == ["instance"] * 3

    asyncio.run(verify_runtime_and_storage_identity_separation())


def test_browser_and_agent_have_distinct_access():
    """Keep browser and agent caller access distinct for each policy."""

    async def verify_browser_and_agent_access_matrix():
        """Check browser, agent, and combined headers against each policy."""
        http_route_definitions = [
            JsonHttpRouteDefinition(
                http_method_name="GET",
                route_path_template="/" + access_policy_option.value,
                request_access_policy=access_policy_option,
                route_action_callback=lambda *_: AggregateCountResponse(count=1),
                response_output_model=AggregateCountResponse,
            )
            for access_policy_option in (
                RequestAccessPolicy.SAME_ORIGIN,
                RequestAccessPolicy.CANVAS_AGENT,
                RequestAccessPolicy.LIBRARY,
                RequestAccessPolicy.EQUIPMENT,
                RequestAccessPolicy.MCP_RETRY,
            )
        ]
        browser_request_headers = {
            "Sec-Fetch-Site": "same-origin",
            "X-AstroPhoto-Local": "1",
        }
        agent_request_headers = {"X-AstroPhoto-Agent": "1"}
        async with create_route_test_client(*http_route_definitions) as http_test_client:
            for route_request_path, expected_status_pair in [
                ("same_origin", (200, 403)),
                ("canvas_agent", (403, 200)),
                ("library", (200, 200)),
                ("equipment", (200, 200)),
                ("mcp_retry", (200, 403)),
            ]:
                for (
                    request_header_values,
                    expected_status_code,
                ) in zip(
                    (
                        browser_request_headers,
                        agent_request_headers,
                        {
                            **browser_request_headers,
                            **agent_request_headers,
                        },
                    ),
                    (*expected_status_pair, 403),
                    strict=True,
                ):
                    access_http_response = await http_test_client.get(
                        HTTP_API_BASE_PATH + "/" + route_request_path,
                        headers=request_header_values,
                    )
                    assert access_http_response.status == expected_status_code

    asyncio.run(verify_browser_and_agent_access_matrix())


def test_runtime_only_diagnostics_ignore_storage_binding_but_require_same_origin():
    """Ignore storage binding for runtime diagnostics while requiring same-origin access."""

    async def verify_runtime_only_diagnostics():
        """Verify denied, accepted, and duplicate-origin diagnostics requests."""
        runtime_diagnostics_route = JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/diagnostics",
            storage_request_scope=RequestStorageScope.RUNTIME,
            request_access_policy=RequestAccessPolicy.SAME_ORIGIN,
            route_action_callback=lambda http_request_context, validated_http_input: AggregateCountResponse(
                count=int(http_request_context.active_storage_binding is None)
            ),
            response_output_model=AggregateCountResponse,
        )
        async with create_route_test_client(runtime_diagnostics_route) as http_test_client:
            diagnostics_request_path = HTTP_API_BASE_PATH + "/diagnostics"
            base_request_headers = {
                RUNTIME_IDENTIFIER_HEADER: "runtime",
                INSTANCE_IDENTIFIER_HEADER: "unopened",
                "X-AstroPhoto-Local": "1",
            }
            denied_diagnostics_response = await http_test_client.get(
                diagnostics_request_path,
                headers=base_request_headers,
            )
            assert denied_diagnostics_response.status == 403
            assert RUNTIME_IDENTIFIER_HEADER not in denied_diagnostics_response.headers
            browser_origin_url = str(http_test_client.make_url("/").origin())
            accepted_diagnostics_response = await http_test_client.get(
                diagnostics_request_path,
                headers={
                    **base_request_headers,
                    "Origin": browser_origin_url,
                },
            )
            assert accepted_diagnostics_response.status == 200
            assert (await accepted_diagnostics_response.json())["count"] == 1
            duplicate_origin_response = await http_test_client.get(
                diagnostics_request_path,
                headers=[
                    ("Origin", browser_origin_url),
                    ("Origin", browser_origin_url),
                ],
            )
            assert duplicate_origin_response.status == 403

    asyncio.run(verify_runtime_only_diagnostics())
