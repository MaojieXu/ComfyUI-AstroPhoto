"""Check HTTP route registration isolation, compatibility, and validation."""

import asyncio

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from tests.support.http import AggregateCountResponse

from astrophoto.api.dependencies import RequestStorageScope
from astrophoto.api.middleware.security import RequestAccessPolicy
from astrophoto.api.router import (
    HTTP_API_BASE_PATH,
    JsonHttpRouteDefinition,
    register_http_routes,
)
from astrophoto.runtime import ApplicationRuntimeContext
from astrophoto.schemas.schema_models import ProtocolInputModel


class CatalogResourceInput(ProtocolInputModel):
    """Declare one required catalog resource path segment."""

    resource_name_text: str


def build_resource_route(route_path_template, resource_model_type=None):
    """Build one public catalog route with optional path validation.

    Args:
        route_path_template: Relative route path including any path parameters.
        resource_model_type: Optional path input model validated for the route.

    Returns:
        JSON route definition serving one catalog count response.
    """
    return JsonHttpRouteDefinition(
        http_method_name="GET",
        route_path_template=route_path_template,
        route_action_callback=lambda _http_request_context, validated_http_input: {
            "count": int(validated_http_input.validated_path_input is not None)
        },
        storage_request_scope=RequestStorageScope.RUNTIME,
        request_access_policy=RequestAccessPolicy.PUBLIC,
        path_input_model=resource_model_type,
        response_output_model=AggregateCountResponse,
    )


def test_registration_is_local_idempotent_and_preserves_host_routes():
    """Register routes locally while preserving an existing host handler."""

    async def verify_route_registration_isolation():
        """Verify repeated registration reuses the runtime owner without duplication."""
        first_route_table, second_route_table = (
            web.RouteTableDef(),
            web.RouteTableDef(),
        )

        @first_route_table.get("/status")
        async def return_host_status_response(incoming_http_request):
            """Return one host-owned status response."""
            return web.Response(text="host")

        registered_route_definitions = [
            build_resource_route("/catalog/{resource_name_text}", CatalogResourceInput),
            build_resource_route("/catalog/projects"),
        ]
        first_runtime_context = ApplicationRuntimeContext("one", True)
        other_runtime_context = ApplicationRuntimeContext("two", True)
        assert (
            register_http_routes(
                first_route_table,
                first_runtime_context,
                registered_route_definitions,
            )
            is first_runtime_context
        )
        assert (
            register_http_routes(
                first_route_table,
                other_runtime_context,
                registered_route_definitions,
            )
            is first_runtime_context
        )
        assert (
            register_http_routes(
                second_route_table,
                other_runtime_context,
                registered_route_definitions,
            )
            is other_runtime_context
        )
        assert len(first_route_table) == 3 and len(second_route_table) == 2
        root_http_application = web.Application()
        root_http_application.add_routes(first_route_table)
        async with TestClient(TestServer(root_http_application)) as http_test_client:
            host_unrelated_response = await http_test_client.get("/status")
            assert await host_unrelated_response.text() == "host"
            assert "X-Request-ID" not in host_unrelated_response.headers
            assert (await (await http_test_client.get(HTTP_API_BASE_PATH + "/catalog/projects")).json())["count"] == 0
            assert (await (await http_test_client.get(HTTP_API_BASE_PATH + "/catalog/videos")).json())["count"] == 1

    asyncio.run(verify_route_registration_isolation())


def test_foreign_and_duplicate_routes_are_rejected_before_registration():
    """Reject foreign, duplicate, and overlapping routes before table mutation."""
    host_route_table = web.RouteTableDef()

    @host_route_table.get(HTTP_API_BASE_PATH + "/taken")
    async def return_foreign_host_response(incoming_http_request):
        """Return one host-owned response at the conflicting route."""
        return web.Response()

    shared_runtime_context = ApplicationRuntimeContext("id", True)
    for invalid_route_batch in (
        [build_resource_route("/ok"), build_resource_route("/taken")],
        [build_resource_route("/ok"), build_resource_route("/ok")],
        [
            build_resource_route("/{resource_name_text}"),
            build_resource_route("/{other_resource_name}"),
        ],
    ):
        with pytest.raises(RuntimeError):
            register_http_routes(
                host_route_table,
                shared_runtime_context,
                invalid_route_batch,
            )
        assert len(host_route_table) == 1


def test_alias_conflict_and_invalid_batch_never_partially_register():
    """Reject alias conflicts and invalid paths without partial registration."""
    host_route_table = web.RouteTableDef()

    @host_route_table.get("/api" + HTTP_API_BASE_PATH + "/resource/{id}")
    async def return_alias_host_response(incoming_http_request):
        """Return one host-owned response at the alias conflict."""
        return web.Response()

    shared_runtime_context = ApplicationRuntimeContext("id", True)
    with pytest.raises(RuntimeError):
        register_http_routes(
            host_route_table,
            shared_runtime_context,
            [
                build_resource_route("/ok"),
                build_resource_route("/resource/{name}"),
            ],
        )
    with pytest.raises(ValueError):
        register_http_routes(
            host_route_table,
            shared_runtime_context,
            [
                build_resource_route("/ok"),
                build_resource_route("/../outside"),
            ],
        )
    assert len(host_route_table) == 1
    register_http_routes(
        host_route_table,
        shared_runtime_context,
        [build_resource_route("/ok")],
    )
    with pytest.raises(RuntimeError):
        register_http_routes(
            host_route_table,
            shared_runtime_context,
            [build_resource_route("/other")],
        )
    assert len(host_route_table) == 2
