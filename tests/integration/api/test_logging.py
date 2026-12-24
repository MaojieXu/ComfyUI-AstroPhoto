import asyncio
import json
from contextlib import closing
from functools import partial
from threading import Event
from uuid import uuid4

from tests.support.http import Count, client_for
from tests.support.logging import read_session_snapshot

from astrophoto.api.dependencies import Scope
from astrophoto.api.middleware import logging as http_logging
from astrophoto.api.middleware.security import AccessPolicy
from astrophoto.api.router import BASE, JsonRoute
from astrophoto.core.config import RuntimeAppSettings, RuntimeLoggingSettings
from astrophoto.core.logging import configure_runtime_logging, get_module_logger
from astrophoto.runtime import Runtime
from astrophoto.schemas.common import InputModel


def test_log_io_does_not_block_event_loop(monkeypatch):
    entered, release, timed_out = Event(), Event(), Event()

    def block(*args, **kwargs):
        entered.set()
        if not release.wait(4):
            timed_out.set()

    async def exercise():
        route = JsonRoute(method="GET", path="/busy", action=lambda *_: Count(count=1), policy=AccessPolicy.LOCAL, response_model=Count)
        async with client_for(route) as client:
            task = asyncio.ensure_future(client.get(BASE + "/busy"))
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                assert not task.done() and not timed_out.is_set()
                # The event loop must be able to release the writer before its watchdog expires.
                release.set()
                assert (await task).status == 200
            finally:
                release.set()

    monkeypatch.setattr(http_logging._logger, "info", block)
    asyncio.run(exercise())


def test_same_callable_has_distinct_template_labels_without_actual_path_values(tmp_path):
    class Key(InputModel):
        id: str

    def listing(ctx, call):
        return Count(count=1)

    async def exercise():
        routes = [
            JsonRoute(
                method="GET",
                path="/" + name + "/{id}",
                path_model=Key,
                policy=AccessPolicy.LOCAL,
                action=partial(listing),
                response_model=Count,
            )
            for name in ("equipment", "equipment-setups")
        ]
        async with client_for(*routes) as client:
            for path in ("/equipment", "/equipment-setups"):
                assert (await client.get(BASE + path + "/private-id")).status == 200

    settings = RuntimeAppSettings(data_home=tmp_path)
    with closing(configure_runtime_logging(settings, str(uuid4()))) as log:
        asyncio.run(exercise())
        raw = read_session_snapshot(log)[1]
        actions = [json.loads(line)["attributes"]["action"] for line in raw.splitlines()]
    assert actions == ["get_equipment_id", "get_equipment_setups_id"]
    assert b"private-id" not in raw


def test_concurrent_requests_correlate_worker_and_http_logs_without_raw_input(tmp_path):
    logger = get_module_logger("test.http")

    def create(ctx, call):
        logger.info("item.created")
        return Count(count=1)

    async def exercise():
        route = JsonRoute(method="POST", path="/create", policy=AccessPolicy.LOCAL, action=create, response_model=Count)
        async with client_for(route) as client:
            requests = [
                client.post(BASE + "/create", headers={"traceparent": f"00-{index:032x}-1234567890abcdef-01"}) for index in range(1, 5)
            ]
            responses = await asyncio.gather(*requests)
            ids = {response.headers["X-Request-ID"]: f"{index:032x}" for index, response in enumerate(responses, 1)}
            assert len(ids) == 4
            invalid = await client.post(BASE + "/create", json={"secret": "sensitive"})
            assert invalid.status == 422
            return ids, invalid.headers["X-Request-ID"]

    settings = RuntimeAppSettings(data_home=tmp_path)
    with closing(configure_runtime_logging(settings, str(uuid4()))) as log:
        ids, failed = asyncio.run(exercise())
        raw = read_session_snapshot(log)[1]
    assert b"sensitive" not in raw and b"secret" not in raw
    rows = [json.loads(line) for line in raw.splitlines()]
    for request_id, trace in ids.items():
        matches = [row for row in rows if row["attributes"]["request_id"] == request_id]
        assert [row["event_name"] for row in matches] == ["item.created", "http.request"]
        assert all(row["attributes"]["trace_id"] == trace for row in matches)
    (failure,) = [row["attributes"] for row in rows if row["attributes"]["request_id"] == failed]
    assert failure["error_code"] == "INVALID_REQUEST" and failure["http_status"] == 422


def test_poll_logging_keeps_denials_and_slow_responses(tmp_path):
    async def exercise():
        route = JsonRoute(
            method="GET",
            path="/poll",
            policy=AccessPolicy.LOCAL,
            scope=Scope.RUNTIME,
            action=lambda *_: Count(count=0),
            response_model=Count,
            poll=True,
        )
        async with client_for(route) as client:
            assert (await client.get(BASE + "/poll")).status == 200
            assert (await client.get(BASE + "/poll", headers={"Origin": "null"})).status == 403
        runtime = Runtime("runtime", True, logging=RuntimeLoggingSettings(slow_background_request_ms=0))
        async with client_for(route, runtime=runtime) as client:
            assert (await client.get(BASE + "/poll")).status == 200

    settings = RuntimeAppSettings(data_home=tmp_path)
    with closing(configure_runtime_logging(settings, str(uuid4()))) as log:
        asyncio.run(exercise())
        rows = [json.loads(line)["attributes"] for line in read_session_snapshot(log)[1].splitlines()]
    assert [row["outcome"] for row in rows] == ["denied", "succeeded"]


def test_logging_failure_never_replays_a_successful_write(monkeypatch, capsys):
    writes = []

    def save(ctx, call):
        writes.append(ctx.request_id)
        return Count(count=len(writes))

    def unavailable(*args, **kwargs):
        raise OSError("private logging failure")

    async def exercise():
        route = JsonRoute(method="POST", path="/save", policy=AccessPolicy.LOCAL, action=save, response_model=Count)
        async with client_for(route) as client:
            response = await client.post(BASE + "/save")
            assert response.status == 200
            assert await response.json() == {"count": 1, "request_id": response.headers["X-Request-ID"]}
            assert writes == [response.headers["X-Request-ID"]]

    monkeypatch.setattr(http_logging._logger, "info", unavailable)
    asyncio.run(exercise())
    stderr = capsys.readouterr().err
    assert f"stage=http_log request_id={writes[0]}" in stderr and "private" not in stderr
