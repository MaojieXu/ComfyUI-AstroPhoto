import asyncio

from tests_new.support.http import client_for

from astrophoto_new.api.router import BASE
from astrophoto_new.api.routes.media_management import routes


def test_media_management_routes_match_the_asset_management_contract():
    registered = {(route.method, route.path): route for route in routes()}
    assert set(registered) == {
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
    async def exercise():
        async with client_for(*routes()) as client:
            response = await client.post(BASE + "/assets/1/open-folder", json={})
            assert response.status == 403
            assert (await response.json())["error"]["code"] == "UNAUTHORIZED_LIBRARY_OPERATION"

    asyncio.run(exercise())
