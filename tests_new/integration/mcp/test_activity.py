import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastmcp import Client
from mcp_types import Implementation
from tests_new.support.http import client_for
from tests_new.support.listener import available_port

from astrophoto_new.api.middleware.security import RUNTIME_HEADER
from astrophoto_new.api.registry import build_routes
from astrophoto_new.api.router import BASE
from astrophoto_new.app import Application
from astrophoto_new.core.config import AppSettings
from astrophoto_new.mcp.activity import ClientActivities
from astrophoto_new.mcp.entrypoints import Entry
from astrophoto_new.mcp.lifecycle import Listener


def context(name="Example", version="1", *, session="not-public"):
    info = SimpleNamespace(name=name, version=version)
    params = SimpleNamespace(client_info=info) if name is not None else None
    request = SimpleNamespace(
        session=SimpleNamespace(client_params=params),
    )
    return SimpleNamespace(fastmcp_context=SimpleNamespace(request_context=request, session_id=session))


def test_unnamed_requests_pass_through_and_failures_are_released():
    async def exercise():
        activity = ClientActivities()

        async def passthrough(ctx):
            assert activity.snapshot()[0].active
            return "ok"

        for request in (SimpleNamespace(fastmcp_context=None), context(None), context("   ")):
            assert await activity.on_call_tool(request, passthrough) == "ok"

        async def fail(ctx):
            assert activity.snapshot()[0].name == "Example"
            raise RuntimeError("operation failed")

        with pytest.raises(RuntimeError, match="operation failed"):
            await activity.on_call_tool(context(version=""), fail)
        assert [row.name for row in activity.snapshot()] == ["Example", None]
        assert not any(row.active for row in activity.snapshot())

    asyncio.run(exercise())


def test_overlap_cancellation_and_late_completion():
    async def exercise():
        activity = ClientActivities()
        waiting = asyncio.Queue()
        release = asyncio.Event()

        async def block(ctx):
            waiting.put_nowait(True)
            await release.wait()

        tasks = [asyncio.create_task(activity.on_call_tool(context(), block)) for _ in range(2)]
        await waiting.get()
        await waiting.get()
        assert len(activity.snapshot()) == 1
        tasks[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await tasks[0]
        assert len(activity.snapshot()) == 1
        activity.close()
        assert not activity.snapshot()
        release.set()
        await tasks[1]
        assert not activity.snapshot()

    asyncio.run(exercise())


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_two_real_clients_share_display_name_and_remain_recent(tmp_path, monkeypatch, mode):
    port = available_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
    original = Entry.run

    async def exercise():
        waiting = asyncio.Queue()

        async def blocked(self, arguments):
            gate = asyncio.Event()
            waiting.put_nowait(gate)
            await gate.wait()
            return await original(self, arguments)

        monkeypatch.setattr(Entry, "run", blocked)
        listener = Listener(trusted_local=True)
        app = Application(AppSettings(extension_id="test", version="1", data_home=tmp_path), trusted_local=True, listener=listener)
        await app.start()
        await listener.retry()
        url = listener.details().url
        assert url == f"http://127.0.0.1:{port}/mcp"
        headers = {"X-AstroPhoto-Local": "1", RUNTIME_HEADER: app.runtime.runtime_id}
        info = Implementation(name="Twin", version="2.7")
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http:

                async def activities():
                    response = await http.get(BASE + "/mcp", headers=headers)
                    assert response.status == 200
                    return (await response.json())["recent_clients"]

                async with Client(url, mode=mode, client_info=info) as a, Client(url, mode=mode, client_info=info) as b:
                    assert await activities() == []
                    calls = []
                    gates = []
                    try:
                        for client in (a, b):
                            calls.append(asyncio.create_task(client.call_tool("usage_guide", {})))
                            gates.append(await asyncio.wait_for(waiting.get(), 3))
                        assert [(c["name"], c["active"]) for c in await activities()] == [("Twin", True)]
                        status = await (await http.get(BASE + "/status", headers=headers)).json()
                        assert status["mcp"] == {"status": "running"}
                        gates[0].set()
                        await calls[0]
                        assert (await activities())[0]["active"]
                        gates[1].set()
                        await calls[1]
                        last = await activities()
                        assert len(last) == 1 and not last[0]["active"]
                        assert datetime.fromisoformat(last[0]["last_seen"]).tzinfo is not None
                    finally:
                        for gate in gates:
                            gate.set()
                        await asyncio.gather(*calls, return_exceptions=True)
        finally:
            await app.close()
        assert not listener.details().recent_clients

    asyncio.run(exercise())


def test_recent_activity_is_bounded_and_expires(monkeypatch):
    from astrophoto_new.mcp import activity

    now = datetime.now(UTC)
    monkeypatch.setattr(activity, "datetime", SimpleNamespace(now=lambda tz: now))
    tracker = ClientActivities()

    async def exercise():
        async def done(_):
            return None

        for i in range(12):
            await tracker.on_call_tool(context(str(i)), done)
        await tracker.on_call_tool(context("4"), done)

    asyncio.run(exercise())
    rows = tracker.snapshot()
    assert len(rows) == 10 and rows[0].name == "4"
    now += timedelta(minutes=30)
    assert not tracker.snapshot()
