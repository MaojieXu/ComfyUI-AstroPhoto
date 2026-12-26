"""Verify request-scoped logging context isolation and restoration."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import pytest
from structlog.contextvars import bound_contextvars, get_contextvars
from tests.support.logging import read_session_snapshot

from astrophoto.core.logging import RuntimeLogHandler, bind_log_context, get_module_logger


def read_rendered_attributes(runtime_log_handler: RuntimeLogHandler) -> list[dict[str, object]]:
    """Decode rendered JSON attributes from the current session snapshot."""
    return [json.loads(encoded_log_line)["attributes"] for encoded_log_line in read_session_snapshot(runtime_log_handler)[1].splitlines()]


def test_nested_context_restores_outer_ids_after_failure(runtime_log_session):
    runtime_module_logger = get_module_logger("test.context")
    with bind_log_context(trace_id="outer", request_id="request"):
        with pytest.raises(RuntimeError), bind_log_context(trace_id="inner", operation_id="op"):
            runtime_module_logger.info("operation.started")
            raise RuntimeError
        runtime_module_logger.info("request.finished")
    runtime_module_logger.info("unrelated.event")
    inner_scope_attributes, restored_scope_attributes, unrelated_scope_attributes = read_rendered_attributes(runtime_log_session)
    assert (
        inner_scope_attributes["trace_id"],
        inner_scope_attributes["request_id"],
        inner_scope_attributes["operation_id"],
    ) == ("inner", "request", "op")
    assert restored_scope_attributes["trace_id"] == "outer" and "operation_id" not in restored_scope_attributes
    assert "trace_id" not in unrelated_scope_attributes and "request_id" not in unrelated_scope_attributes


def test_concurrent_async_requests_do_not_share_context(runtime_log_session):
    runtime_module_logger = get_module_logger("test.async")

    async def log_request_context(request_sequence_index):
        """Bind one request identifier and emit a worker-thread log entry.

        Args:
            request_sequence_index: Request identifier used for context binding and the logged count.
        """
        with bind_log_context(request_id=str(request_sequence_index)):
            await asyncio.sleep(0)
            await asyncio.to_thread(runtime_module_logger.info, "http.request", file_count=request_sequence_index)

    async def run_parallel_requests():
        """Run all concurrent request-context checks on one event loop."""
        await asyncio.gather(*(log_request_context(request_sequence_index) for request_sequence_index in range(8)))

    asyncio.run(run_parallel_requests())
    request_attribute_records = read_rendered_attributes(runtime_log_session)
    assert len(request_attribute_records) == 8
    assert all(
        request_log_attributes["request_id"] == str(request_log_attributes["file_count"])
        for request_log_attributes in request_attribute_records
    )


def test_explicit_context_copy_is_scoped_to_one_worker_call(runtime_log_session):
    worker_module_logger = get_module_logger("test.worker")
    with ThreadPoolExecutor(max_workers=1) as single_worker_executor:
        with bind_log_context(operation_id="first"):
            single_worker_executor.submit(copy_context().run, worker_module_logger.info, "operation.started").result()
        single_worker_executor.submit(worker_module_logger.info, "operation.finished").result()
    scoped_context_attributes, unscoped_context_attributes = read_rendered_attributes(runtime_log_session)
    assert scoped_context_attributes["operation_id"] == "first"
    assert "operation_id" not in unscoped_context_attributes


def test_foreign_structlog_context_cannot_supply_project_ids(runtime_log_session):
    foreign_module_logger = get_module_logger("test.worker")
    with bound_contextvars(operation_id="foreign", request_id="host"):
        with bind_log_context(request_id="ours"):
            asyncio.run(asyncio.to_thread(foreign_module_logger.info, "project.started"))
        assert get_contextvars()["request_id"] == "host"
    [rendered_context_attributes] = read_rendered_attributes(runtime_log_session)
    assert rendered_context_attributes["request_id"] == "ours"
    assert "operation_id" not in rendered_context_attributes
