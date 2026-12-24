import asyncio
from threading import Event

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.dependencies import Scope
from astrophoto.api.middleware.security import AccessPolicy
from astrophoto.api.router import BASE, JsonRoute
from astrophoto.host.extension import install


def route(action):
    return JsonRoute(
        method="GET", path="/check", action=action, scope=Scope.RUNTIME, policy=AccessPolicy.PUBLIC, response_model=None, status=204
    )


def test_host_registration_is_exclusive_and_precedes_freeze(make_app, tmp_path):
    host, table = web.Application(), web.RouteTableDef()
    app = make_app()
    other = make_app()
    routes = [route(lambda *_: None)]
    install(host, table, app, routes)
    install(host, table, app, routes)
    assert len(table) == len(host.cleanup_ctx) == 1
    with pytest.raises(RuntimeError, match="owns"):
        install(host, table, other, routes)
    with pytest.raises(RuntimeError, match="owns"):
        install(web.Application(), table, other, routes)
    assert app.runtime.runtime_id != other.runtime.runtime_id
    host.freeze()
    with pytest.raises(RuntimeError, match="closed"):
        install(host, table, app, routes)
    assert not (tmp_path / "logs").exists()


def test_shutdown_rejects_new_requests_and_drains_real_http(make_app):
    entered, release, exited = Event(), Event(), Event()

    def action(*_):
        entered.set()
        assert release.wait(5)
        exited.set()

    async def exercise():
        host, table = web.Application(), web.RouteTableDef()
        app = make_app()
        install(host, table, app, [route(action)])
        host.add_routes(table)
        async with TestClient(TestServer(host)) as client:
            await app.start()
            request = asyncio.create_task(client.get(BASE + "/check"))
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                await host.shutdown()
                closing = asyncio.create_task(app.close())
                assert (await client.get(BASE + "/check")).status == 503
                assert not closing.done()
            finally:
                release.set()
            await asyncio.wait_for(closing, 3)
            assert exited.is_set()
            assert (await request).status == 204
        await app.close()
        with pytest.raises(RuntimeError, match="restart"):
            await app.start()

    asyncio.run(exercise())


def test_runner_cleanup_releases_session_file(make_app, tmp_path):
    async def exercise():
        for _ in range(2):
            host = web.Application()
            app = make_app()
            install(host, web.RouteTableDef(), app)
            runner = web.AppRunner(host)
            await runner.setup()
            with app.operation() as admitted:
                assert admitted
            await runner.cleanup()
            with app.operation() as admitted:
                assert not admitted
            for path in (tmp_path / "logs").iterdir():
                path.unlink()

    asyncio.run(exercise())


def test_unknown_root_keeps_runtime_available_without_logging(make_app, tmp_path):
    async def exercise():
        (tmp_path / "logs").touch()
        app = make_app()
        host = web.Application()
        install(host, web.RouteTableDef(), app)
        runner = web.AppRunner(host)
        await runner.setup()
        assert app.storage.library_lifecycle_status == "unavailable"
        with app.operation() as admitted:
            assert admitted
        await runner.cleanup()

    asyncio.run(exercise())
