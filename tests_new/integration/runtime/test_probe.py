"""Real HTTP, Streamable HTTP MCP and SQLite; only the host event sink is a test double."""

import asyncio
import json
import sqlite3
import sys
from contextlib import asynccontextmanager, closing
from threading import Barrier, Event
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from fastmcp import Client
from tests_new.support.listener import available_port
from tests_new.support.probe import Probe
from tests_new.support.probe_adapters import probe_catalog, probe_routes

from astrophoto_new.api.middleware.security import INSTANCE_HEADER, RUNTIME_HEADER
from astrophoto_new.api.router import BASE
from astrophoto_new.database import Database
from astrophoto_new.database.schema import create_database
from astrophoto_new.host.events import MCP_ACTIVITY, RESOURCE_CHANGED
from astrophoto_new.host.extension import load_extension

PATH = BASE + "/test/probe"


@asynccontextmanager
async def opened(root, monkeypatch, send, *, isolated=True):
    host = web.Application()
    server = SimpleNamespace(app=host, routes=web.RouteTableDef(), send_sync=send)
    settings = SimpleNamespace(listen="127.0.0.1", port=0, multi_user=False, enable_cors_header=None)
    monkeypatch.setitem(sys.modules, "server", SimpleNamespace(PromptServer=SimpleNamespace(instance=server)))
    monkeypatch.setitem(sys.modules, "comfy.cli_args", SimpleNamespace(args=settings))
    monkeypatch.setenv("ASTROPHOTO_DATA_HOME", str(root))
    port = available_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
    app = load_extension(services=Probe, routes=probe_routes(), catalog=probe_catalog) if isolated else load_extension()
    host.add_routes(server.routes)
    async with TestClient(TestServer(host)) as http:
        async with asyncio.timeout(10):
            while app.listener.summary().status == "starting":
                await asyncio.sleep(0.01)
        assert app.listener.details().url == f"http://127.0.0.1:{port}/mcp"
        headers = {"X-AstroPhoto-Local": "1", RUNTIME_HEADER: app.runtime.runtime_id, INSTANCE_HEADER: app.storage.instance_id}
        async with Client(app.listener.details().url) as mcp:
            yield http, mcp, headers


async def read(http, headers):
    response = await http.get(PATH, headers=headers)
    assert response.status == 200
    data = await response.json()
    assert data.pop("request_id") == response.headers["X-Request-ID"]
    return data


async def write(mcp, data):
    return await mcp.call_tool("call_tool", {"name": "probe_set", "arguments": data}, raise_on_error=False)


def test_shared_record_and_scoped_events(tmp_path, monkeypatch):
    async def exercise():
        events = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def send(name, data):
            if name == RESOURCE_CHANGED:
                loop.call_soon_threadsafe(events.put_nowait, (name, data))

        async with opened(tmp_path, monkeypatch, send) as (http, mcp, headers):
            expected = (
                "astrophoto.resources.changed",
                {"runtime_id": headers[RUNTIME_HEADER], "instance_id": headers[INSTANCE_HEADER], "scope": "equipment"},
            )
            assert await read(http, headers) == {"value": "before", "row_version": 1}
            data = {"value": "after", "expected_version": 1}
            denied = await http.patch(PATH, headers={**headers, INSTANCE_HEADER: "other"}, json=data)
            assert denied.status == 409
            invalid = await http.patch(PATH, headers=headers, json={**data, "extra": 2})
            assert invalid.status == 422
            assert not (await write(mcp, {"value": "before", "expected_version": 1})).is_error
            assert events.empty()
            changed = await write(mcp, data)
            assert await asyncio.wait_for(events.get(), 2) == expected
            assert await read(http, headers) == changed.structured_content == {"value": "after", "row_version": 2}
            response = await http.patch(PATH, headers=headers, json={"value": "reverse", "expected_version": 2})
            assert response.status == 200
            assert await asyncio.wait_for(events.get(), 2) == expected
            result = await mcp.call_tool("call_tool", {"name": "probe_get"})
            assert result.structured_content == await read(http, headers) == {"value": "reverse", "row_version": 3}
            assert events.empty()

    asyncio.run(exercise())


def test_same_version_race_has_one_commit_and_one_event(tmp_path, monkeypatch):
    events = []
    barrier = Barrier(2, timeout=5)
    original = Probe.set

    def compete(self, *args, **kwargs):
        barrier.wait()
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Probe, "set", compete)

    async def exercise():
        async with opened(tmp_path, monkeypatch, lambda name, data: events.append(data) if name == RESOURCE_CHANGED else None) as (
            http,
            mcp,
            headers,
        ):
            response, tool = await asyncio.gather(
                http.patch(PATH, headers=headers, json={"value": "http", "expected_version": 1}),
                write(mcp, {"value": "mcp", "expected_version": 1}),
            )
            assert response.status in (200, 409)
            assert tool.is_error == (response.status == 200)
            conflict = json.loads(tool.content[0].text) if tool.is_error else await response.json()
            assert conflict["error"]["code"] == "REVISION_CONFLICT"
            assert len(events) == 1
            record = await read(http, headers)
            assert record == {"value": "http" if tool.is_error else "mcp", "row_version": 2}
            assert (await mcp.call_tool("call_tool", {"name": "probe_get"})).structured_content == record

    asyncio.run(exercise())


def test_delivery_failure_does_not_repeat_or_reject_commits(tmp_path, monkeypatch):
    attempts = []

    def fail(name, data):
        if name != RESOURCE_CHANGED:
            return
        attempts.append(data)
        raise RuntimeError("private event failure")

    async def exercise():
        async with opened(tmp_path, monkeypatch, fail) as (http, mcp, headers):
            assert not (await write(mcp, {"value": "mcp", "expected_version": 1})).is_error
            response = await http.patch(PATH, headers=headers, json={"value": "http", "expected_version": 2})
            assert response.status == 200
            assert await read(http, headers) == {"value": "http", "row_version": 3}
            assert len(attempts) == 2

    asyncio.run(exercise())
    assert "private event failure" not in "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "logs").glob("*.jsonl"))


def test_default_host_does_not_offer_probe(tmp_path, monkeypatch):
    async def exercise():
        async with opened(tmp_path, monkeypatch, lambda *_: None, isolated=False) as (http, mcp, headers):
            status = await (await http.get(BASE + "/status", headers={"X-AstroPhoto-Local": "1"})).json()
            assert status["runtime_id"] == headers[RUNTIME_HEADER]
            assert status["storage"]["instance_id"] == headers[INSTANCE_HEADER]
            assert status["storage"]["status"] == "ready"
            details = await (await http.get(BASE + "/mcp", headers=headers)).json()
            assert details["status"] == "running"
            assert (await http.get(PATH, headers=headers)).status == 404
            assert (await http.patch(PATH, headers=headers, json={})).status == 404
            assert (await mcp.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
            result = await write(mcp, {"value": "hidden", "expected_version": 1})
            assert result.is_error and json.loads(result.content[0].text)["error"]["code"] == "UNKNOWN_TOOL"

    asyncio.run(exercise())


def test_activity_during_write_is_not_a_commit(tmp_path, monkeypatch):
    original = Probe.set
    inside, release = Event(), Event()

    def pause():
        inside.set()
        assert release.wait(8)

    def blocked(self, value, expected_version):
        return original(self, value, expected_version, before_commit=pause)

    monkeypatch.setattr(Probe, "set", blocked)

    async def exercise():
        loop = asyncio.get_running_loop()
        activity = asyncio.Queue()
        changes = []

        def send(name, data):
            if name == MCP_ACTIVITY:
                loop.call_soon_threadsafe(activity.put_nowait, data)
            elif name == RESOURCE_CHANGED:
                changes.append(data)

        async with opened(tmp_path, monkeypatch, send) as (_, mcp, headers):
            task = asyncio.create_task(write(mcp, {"value": "activity", "expected_version": 1}))
            try:
                assert await asyncio.to_thread(inside.wait, 3)
                assert await asyncio.wait_for(activity.get(), 3) == {"runtime_id": headers[RUNTIME_HEADER]}
                assert not changes
            finally:
                release.set()
            assert not (await task).is_error
            assert changes == [{"runtime_id": headers[RUNTIME_HEADER], "instance_id": headers[INSTANCE_HEADER], "scope": "equipment"}]

    asyncio.run(exercise())


def test_database_swapped_while_idle_rejects_both_adapters(tmp_path, monkeypatch):
    replacement = tmp_path / "replacement"
    replacement.mkdir()
    path = replacement / "astrophoto.sqlite3"
    create_database(path, "other")
    with closing(Database(path, instance_id="other")) as db:
        Probe(db)
    changes = []

    def send(name, data):
        if name == RESOURCE_CHANGED:
            changes.append(data)

    async def exercise():
        root = tmp_path / "owner"
        async with opened(root, monkeypatch, send) as (http, mcp, headers):
            assert await read(http, headers) == {"value": "before", "row_version": 1}
            (root / "database").rename(tmp_path / "original")
            replacement.rename(root / "database")
            update = {"value": "must-not-write", "expected_version": 1}
            for response in (await http.get(PATH, headers=headers), await http.patch(PATH, headers=headers, json=update)):
                assert response.status == 503
                assert (await response.json())["error"]["code"] == "DATABASE_IDENTITY_MISMATCH"
            for result in (await mcp.call_tool("call_tool", {"name": "probe_get"}, raise_on_error=False), await write(mcp, update)):
                assert result.is_error
                assert result.structured_content["error"]["code"] == "DATABASE_IDENTITY_MISMATCH"
        for folder in (root / "database", tmp_path / "original"):
            with closing(sqlite3.connect(folder / "astrophoto.sqlite3")) as conn:
                assert conn.execute("SELECT value,row_version FROM probe").fetchall() == [("before", 1)]
        assert changes == []

    asyncio.run(exercise())
