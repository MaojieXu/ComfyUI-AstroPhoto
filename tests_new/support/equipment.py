"""Protocol-level clients for the production equipment service on a temporary root."""

from contextlib import asynccontextmanager

CAMERA = {"name": "Main", "product_name": "ASI2600", "equipment_type": "camera"}
LOCAL = {"X-AstroPhoto-Local": "1"}
RUNTIME = "X-AstroPhoto-Runtime-ID"
INSTANCE = "X-AstroPhoto-Instance-ID"


@asynccontextmanager
async def application(root):
    from astrophoto_new.app import Application
    from astrophoto_new.core.config import AppSettings

    app = Application(AppSettings(data_home=root), trusted_local=True)
    await app.start()
    try:
        yield app
    finally:
        await app.close()


@asynccontextmanager
async def http_app(root, groups=None):
    from tests_new.support.http import client_for

    from astrophoto_new.api.registry import build_routes

    async with application(root) as app, client_for(*build_routes(app, groups=groups), runtime=app.runtime) as http:
        headers = {**LOCAL, RUNTIME: app.runtime.runtime_id, INSTANCE: app.storage.instance_id or "unavailable"}
        yield http, headers


async def request(http, headers, method, path, status=200, **kwargs):
    from astrophoto_new.api.router import BASE

    async with http.request(method, BASE + path, headers=headers, **kwargs) as response:
        assert response.status == status, (path, response.status, await response.text())
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Request-ID"]
        if status == 204:
            assert await response.read() == b""
            return None
        body = await response.json()
        assert body.pop("request_id") == response.headers["X-Request-ID"]
        assert "name_key" not in str(body) and "first_used_at_utc" not in str(body)
        return body["error"] if status >= 400 else body


async def call(client, operation, **kwargs):
    result = await client.call_tool("call_tool", {"name": "equipment_" + operation, "arguments": kwargs})
    assert not result.is_error
    return result.structured_content
