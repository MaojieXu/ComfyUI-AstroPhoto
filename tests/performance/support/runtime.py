"""Temporary production application, HTTP and MCP setup for opt-in benchmarks."""

from __future__ import annotations

import asyncio
import os
import socket
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.middleware.security import INSTANCE_HEADER, RUNTIME_HEADER
from astrophoto.api.registry import build_routes
from astrophoto.api.router import register_routes
from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp.lifecycle import Listener
from astrophoto.mcp.registry import build_catalog
from astrophoto.services.workflow import WorkflowClientRouterService
from astrophoto.storage.library.runtime import LibraryServiceBinding


def available_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _listener_with_port(port: int, holder: dict[str, Application[Any]]) -> Listener:
    keys = ("ASTROPHOTO_MCP_PORT", "ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS")
    saved = {key: os.environ.get(key) for key in keys}
    os.environ["ASTROPHOTO_MCP_PORT"] = str(port)
    os.environ.pop("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", None)
    try:
        return Listener(
            trusted_local=True,
            catalog_factory=lambda: build_catalog(holder["app"]),
        )
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@asynccontextmanager
async def application(
    root: Path, *, listener: bool = False, settings: RuntimeAppSettings | None = None, workflow: WorkflowClientRouterService | None = None
):
    root = root.expanduser().resolve()
    settings = settings or RuntimeAppSettings(data_home=root)
    settings.data_home.mkdir(parents=True, exist_ok=True)
    holder: dict[str, Application[Any]] = {}
    listener_obj = _listener_with_port(available_port(), holder) if listener else None
    app = Application(settings, trusted_local=True, listener=listener_obj)
    if workflow is not None:
        app.workflow = workflow
    holder["app"] = app
    await app.start()
    try:
        if listener_obj is not None:
            async with asyncio.timeout(15):
                while listener_obj.summary().status == "starting":
                    await asyncio.sleep(0.02)
            if listener_obj.summary().status != "running":
                raise RuntimeError(f"MCP listener did not start: {listener_obj.summary()}")
        yield app
    finally:
        await app.close()


def auth_headers(app: Application[Any]) -> dict[str, str]:
    return {
        "X-AstroPhoto-Local": "1",
        RUNTIME_HEADER: app.runtime.runtime_id,
        INSTANCE_HEADER: app.storage.library_instance_identifier or "unavailable",
    }


@asynccontextmanager
async def http_client(app: Application[Any], groups: tuple[str, ...] | None = None):
    host = web.Application()
    table = web.RouteTableDef()
    register_routes(table, app.runtime, build_routes(app, groups=groups))
    host.add_routes(table)
    async with TestClient(TestServer(host)) as client:
        yield client, auth_headers(app)


class InlineRunner:
    """Synchronous operation trigger used by isolated service benchmarks."""

    def __init__(self, database, settings) -> None:
        self.media_runtime_settings = settings
        self.database = database
        self.jobs = {}

    @contextmanager
    def acquire_library_binding(self):
        """Borrow the benchmark library for this synchronous job."""
        yield LibraryServiceBinding(self.database.library_instance_id, object())

    def submit_media_operation(self, media_operation_id, media_work_callback) -> None:
        """Defer one accepted job until the benchmark starts its measured step.

        Args:
            media_operation_id: Key used to start the accepted job.
            media_work_callback: Production worker that receives operation control.
        """
        self.jobs[media_operation_id] = media_work_callback

    def request_operation_cancel(self, _media_operation_id) -> bool:
        """Acknowledge the cancellation without starting an actual thread.

        Args:
            _media_operation_id: Accepted job addressed by the caller.
        """
        return True
