import asyncio

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from tests_new.support.http import Count

from astrophoto_new.api.dependencies import Scope
from astrophoto_new.api.middleware.security import AccessPolicy
from astrophoto_new.api.router import BASE, JsonRoute, register_routes
from astrophoto_new.runtime import Runtime
from astrophoto_new.schemas.common import InputModel


class Resource(InputModel):
    resource: str


def route(path, model=None):
    return JsonRoute(
        method="GET",
        path=path,
        action=lambda ctx, call: {"count": int(call.path is not None)},
        scope=Scope.RUNTIME,
        policy=AccessPolicy.PUBLIC,
        path_model=model,
        response_model=Count,
    )


def test_registration_is_local_idempotent_and_preserves_host_routes():
    async def exercise():
        first, second = web.RouteTableDef(), web.RouteTableDef()

        @first.get("/status")
        async def unrelated(request):
            return web.Response(text="host")

        routes = [route("/catalog/{resource}", Resource), route("/catalog/projects")]
        runtime = Runtime("one", True)
        other = Runtime("two", True)
        assert register_routes(first, runtime, routes) is runtime
        assert register_routes(first, other, routes) is runtime
        assert register_routes(second, other, routes) is other
        assert len(first) == 3 and len(second) == 2
        app = web.Application()
        app.add_routes(first)
        async with TestClient(TestServer(app)) as client:
            unrelated_response = await client.get("/status")
            assert await unrelated_response.text() == "host"
            assert "X-Request-ID" not in unrelated_response.headers
            assert (await (await client.get(BASE + "/catalog/projects")).json())["count"] == 0
            assert (await (await client.get(BASE + "/catalog/videos")).json())["count"] == 1

    asyncio.run(exercise())


def test_foreign_and_duplicate_routes_are_rejected_before_registration():
    table = web.RouteTableDef()

    @table.get(BASE + "/taken")
    async def foreign(request):
        return web.Response()

    for routes in ([route("/ok"), route("/taken")], [route("/ok"), route("/ok")], [route("/{name}"), route("/{other}")]):
        with pytest.raises(RuntimeError):
            register_routes(table, Runtime("id", True), routes)
        assert len(table) == 1


def test_alias_conflict_and_invalid_batch_never_partially_register():
    table = web.RouteTableDef()

    @table.get("/api" + BASE + "/resource/{id}")
    async def host_alias(request):
        return web.Response()

    runtime = Runtime("id", True)
    with pytest.raises(RuntimeError):
        register_routes(table, runtime, [route("/ok"), route("/resource/{name}")])
    with pytest.raises(ValueError):
        register_routes(table, runtime, [route("/ok"), route("/../outside")])
    assert len(table) == 1
    register_routes(table, runtime, [route("/ok")])
    with pytest.raises(RuntimeError):
        register_routes(table, runtime, [route("/other")])
    assert len(table) == 2
