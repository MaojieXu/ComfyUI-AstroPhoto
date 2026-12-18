import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import pytest
from structlog.contextvars import bound_contextvars, get_contextvars

from astrophoto_new.core.logging import SessionLog, get_logger, log_context


def attributes(session: SessionLog) -> list[dict[str, object]]:
    return [json.loads(line)["attributes"] for line in session.snapshot()[1].splitlines()]


def test_nested_context_restores_outer_ids_after_failure(session):
    logger = get_logger("test.context")
    with log_context(trace_id="outer", request_id="request"):
        with pytest.raises(RuntimeError), log_context(trace_id="inner", operation_id="op"):
            logger.info("operation.started")
            raise RuntimeError
        logger.info("request.finished")
    logger.info("unrelated.event")
    first, second, last = attributes(session)
    assert (first["trace_id"], first["request_id"], first["operation_id"]) == ("inner", "request", "op")
    assert second["trace_id"] == "outer" and "operation_id" not in second
    assert "trace_id" not in last and "request_id" not in last


def test_concurrent_async_requests_do_not_share_context(session):
    logger = get_logger("test.async")

    async def request(index):
        with log_context(request_id=str(index)):
            await asyncio.sleep(0)
            await asyncio.to_thread(logger.info, "http.request", file_count=index)

    async def run():
        await asyncio.gather(*(request(index) for index in range(8)))

    asyncio.run(run())
    rows = attributes(session)
    assert len(rows) == 8
    assert all(row["request_id"] == str(row["file_count"]) for row in rows)


def test_explicit_context_copy_is_scoped_to_one_worker_call(session):
    logger = get_logger("test.worker")
    with ThreadPoolExecutor(max_workers=1) as pool:
        with log_context(operation_id="first"):
            pool.submit(copy_context().run, logger.info, "operation.started").result()
        pool.submit(logger.info, "operation.finished").result()
    first, last = attributes(session)
    assert first["operation_id"] == "first"
    assert "operation_id" not in last


def test_foreign_structlog_context_cannot_supply_project_ids(session):
    logger = get_logger("test.worker")
    with bound_contextvars(operation_id="foreign", request_id="host"):
        with log_context(request_id="ours"):
            asyncio.run(asyncio.to_thread(logger.info, "project.started"))
        assert get_contextvars()["request_id"] == "host"
    [row] = attributes(session)
    assert row["request_id"] == "ours"
    assert "operation_id" not in row
