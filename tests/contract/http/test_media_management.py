"""Check media management HTTP route registration and authorization order."""

import asyncio

from tests.support.http import create_route_test_client

from astrophoto.api.router import HTTP_API_BASE_PATH
from astrophoto.api.routes.media_management import build_media_management_routes


def test_media_management_routes_match_the_asset_management_contract():
    """Register the complete documented media management HTTP route set."""
    route_definitions_by_route_key = {
        (
            http_route_definition.http_method_name,
            http_route_definition.route_path_template,
        ): http_route_definition
        for http_route_definition in build_media_management_routes()
    }
    assert set(route_definitions_by_route_key) == {
        ("POST", "/assets/{id}/open-folder"),
        ("GET", "/assets/{id}/files/{file_id}/deletion-impact"),
        ("DELETE", "/assets/{id}/files/{file_id}"),
        ("GET", "/assets/{id}/deletion-impact"),
        ("DELETE", "/assets/{id}"),
        ("POST", "/assets/{id}/files/{file_id}/repairs"),
        ("POST", "/asset-export-destinations"),
        ("POST", "/assets/{id}/exports"),
        ("GET", "/asset-exports/{id}"),
        ("POST", "/asset-exports/{id}/verify"),
        ("POST", "/asset-exports/{id}/cancel"),
    }


def test_media_management_routes_require_library_authorization_before_action():
    """Reject unauthorized media management requests before running their action."""

    async def check_route_authorization():
        """Submit one unauthorized request through the real route definition."""
        async with create_route_test_client(
            *build_media_management_routes()
        ) as http_test_client:
            denied_http_response = await http_test_client.post(HTTP_API_BASE_PATH + "/assets/1/open-folder", json={})
            assert denied_http_response.status == 403
            assert (await denied_http_response.json())["error"]["code"] == ("UNAUTHORIZED_LIBRARY_OPERATION")

    asyncio.run(check_route_authorization())
