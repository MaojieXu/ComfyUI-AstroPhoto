import asyncio
import json
from contextlib import nullcontext
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api import dispatch
from astrophoto.api.contract import OutputModel, RouteSpec
from astrophoto.api.dispatch import handler
from astrophoto.core.errors import StorageError
from astrophoto.system import runlog
from astrophoto.system.startup_log import StartupLog

class Ok(OutputModel):
    ok: bool


BROWSER = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}


def _client(runtime, *specs):
    app = web.Application()
    for spec in specs:
        app.router.add_route(spec.method, spec.path, handler(runtime, spec))
    return TestClient(TestServer(app))


def test_quiet_success_is_not_recorded_but_failure_is(tmp_path, monkeypatch):
    writer = runlog.RunLog()
    session = StartupLog(tmp_path / "logs", "test")
    writer.start(session)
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
            with monkeypatch.context() as clock:
                ticks = iter((0.0, 1.5, 3.0, 5.0))
                clock.setattr(dispatch, "monotonic", lambda: next(ticks))
                assert (await client.get("/quiet", headers=BROWSER)).status == 200
                assert (await client.get("/quiet", headers=BROWSER)).status == 200
            assert (await client.get("/quiet-fail", headers=BROWSER)).status == 422

    try:
        asyncio.run(exercise())
        events = [json.loads(line) for line in session.snapshot()[1].splitlines()]
    finally:
        writer.close()
    slow, rejected = events
    assert slow["severity_text"] == "WARN"
    assert slow["attributes"]["threshold_ms"] == slow["attributes"]["duration_ms"] == 2000
    assert rejected["event_name"] == "http.request"
    attributes = rejected["attributes"]
    assert attributes["outcome"] == "rejected"
    assert (attributes["method"], attributes["route"], attributes["http_status"]) == (
        "GET", "/quiet-fail", 422)
