"""Cancellation-safe dispatch of synchronous work holding live resources."""

import asyncio
from collections.abc import Callable
from contextvars import copy_context
from threading import Event
from typing import Literal

from .logging import fallback, get_logger


async def run_blocking[T](work: Callable[[], T], *, source: Literal["app", "http", "mcp", "core"] = "core") -> T:
    """Skip queued work on cancellation and observe any worker already holding resources."""
    cancelled = Event()

    def invoke() -> T:
        if cancelled.is_set():
            raise asyncio.CancelledError
        return work()

    # Loop-wide task cancellation must not cancel a wrapper before its thread exits.
    task = asyncio.get_running_loop().run_in_executor(None, copy_context().run, invoke)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        cancelled.set()
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not task.cancelled() and (failure := task.exception()) is not None:
            try:
                await asyncio.to_thread(
                    get_logger(__name__).error,
                    f"{source}.worker_failed",
                    source="mcp" if source == "mcp" else "backend",
                    phase="cancelled",
                    error=failure,
                )
            except Exception as exc:
                fallback(f"stage=worker_log exception={type(exc).__name__}")
        raise
