import asyncio
import json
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
    writer = runlog.RunLog()
    writer.attach(tmp_path)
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
    finally:
        writer.close()
    (path,) = (tmp_path / "runtime/logs/host").glob("*.jsonl")
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(events) == 1
    assert events[0]["event"] == "http.request"
    assert events[0]["outcome"] == "failed"
    assert events[0]["http_status"] == 422
    assert events[0]["method"] == "GET"
    assert events[0]["route"] == "/quiet-fail"
