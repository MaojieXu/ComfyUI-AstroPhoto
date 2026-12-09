import asyncio
from contextlib import nullcontext
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.contract import OutputModel, RouteSpec
from astrophoto.api.dispatch import handler
from astrophoto.core.errors import StorageError
from astrophoto.system import runlog

class Ok(OutputModel):
    ok: bool


BROWSER = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}


def _client(runtime, *specs):
    app = web.Application()
    for spec in specs:
        app.router.add_route(spec.method, spec.path, handler(runtime, spec))
    return TestClient(TestServer(app))


def test_quiet_success_is_not_recorded_but_failure_is(tmp_path):
    (tmp_path / "runtime/logs").mkdir(parents=True)
    (tmp_path / "runtime/locks").mkdir(parents=True)
    writer = runlog.RunLog()
    writer.attach(tmp_path)
    from time import monotonic, sleep
    deadline = monotonic() + 10
    while not writer.capabilities()["available"] and monotonic() < deadline:
        sleep(0.02)
    runtime = SimpleNamespace(trusted_local=True, storage=object(), runlog=writer,
                              lifecycle=SimpleNamespace(storage_request=lambda: nullcontext(object())))

    def ok(_service, _call):
        return {"ok": True}

    def fail(_service, _call):
        raise StorageError("INVALID_REQUEST")

    async def exercise():
        quiet = RouteSpec("GET", "/quiet", ok, group="test", auth="storage", quiet=True, response_model=Ok)
        quiet_fail = RouteSpec("GET", "/quiet-fail", fail, group="test", auth="storage", quiet=True)
        async with _client(runtime, quiet, quiet_fail) as client:
            assert (await client.get("/quiet", headers=BROWSER)).status == 200
            assert (await client.get("/quiet-fail", headers=BROWSER)).status == 422

    try:
        asyncio.run(exercise())
        writer.flush()
        events = writer.range_events(0, 2 ** 62, 10)
    finally:
        writer.close()
    assert len(events) == 1
    assert events[0]["event_name"] == "http.request"
    assert events[0]["outcome"] == "rejected"
    assert events[0]["attrs"] == {"method": "GET", "route": "/quiet-fail", "http_status": 422}
