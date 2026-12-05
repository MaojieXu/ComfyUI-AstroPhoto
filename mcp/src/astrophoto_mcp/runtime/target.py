"""Discover a local AstroPhoto host and bind one target to each MCP call."""

import asyncio
import json
import os
import sys
from contextvars import ContextVar
from pathlib import Path

import psutil
from fastmcp.exceptions import ToolError

from ..clients.status import inspect_host
from .task_origins import TaskOrigins, task_database

active_target = ContextVar("astrophoto_target", default=None)


def owns_listener(pid, port):
    try:
        return any(
            item.status == psutil.CONN_LISTEN and item.laddr.port == port
            and item.laddr.ip in {"127.0.0.1", "0.0.0.0"}
            for item in psutil.Process(pid).net_connections(kind="tcp4")
        )
    except (psutil.Error, OSError):
        return False


def desktop_ports():
    """Require a live listener owned by the PID recorded in the Desktop lock."""
    if sys.platform == "win32":
        parent = Path(os.environ.get("APPDATA", "")) / "Comfy Desktop" / "port-locks"
    elif sys.platform == "darwin":
        parent = Path.home() / "Library/Application Support/Comfy Desktop/port-locks"
    else:
        parent = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "comfyui-desktop-2" / "port-locks"
    ports = set()
    for file in parent.glob("port-*.json"):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            port = int(file.stem.removeprefix("port-"))
            pid = data.get("pid") if isinstance(data, dict) else None
            if 1 <= port <= 65535 and type(pid) is int and pid > 0 and owns_listener(pid, port):
                ports.add(port)
        except (OSError, ValueError, TypeError):
            continue
    return ports


class LocalTarget:
    def __init__(self, transport=None, *, session=None):
        self.transport = transport
        self.session = session
        self.lock = asyncio.Lock()
        self.selected = None
        self.selected_identity = None
        self.candidates = []
        self.tasks = TaskOrigins(task_database())
        self.identities = {}
        self.data_homes = {}
        self.health = {}
        self.statuses = {}

    async def probe(self, url, *, require_management=True):
        reachable, status = await inspect_host(url, self.transport, session=self.session)
        self.health[url] = reachable
        self.statuses.pop(url, None)
        self.data_homes.pop(url, None)
        self.identities.pop(url, None)
        if status is None or not status.registered:
            return False
        self.statuses[url] = status
        if not status.has_library or (require_management and not status.management_available):
            return False
        self.data_homes[url] = status.data_home
        self.identities[url] = status.storage_instance_id
        return True

    async def discover(self, *, required_identity=None):
        async def available(ports):
            urls = [f"http://127.0.0.1:{port}/" for port in sorted(ports)]
            results = await asyncio.gather(*(self.probe(url) for url in urls))
            return [url for url, valid in zip(urls, results) if valid]

        ports = await asyncio.to_thread(desktop_ports)
        self.health.clear()
        self.statuses.clear()
        self.identities.clear()
        self.data_homes.clear()
        self.candidates = await available(ports)
        required = required_identity or self.selected_identity
        if not self.candidates or (required is not None and not any(self.identities[url] == required for url in self.candidates)):
            self.candidates.extend(await available({8000, 8188} - ports))
        matches = [url for url in self.candidates if self.identities[url] == self.selected_identity]
        self.selected = matches[0] if len(matches) == 1 else None
        return self.candidates

    async def choose(self):
        candidates = await self.discover()
        if self.selected:
            return self.selected
        if self.selected_identity is not None:
            raise ToolError("SELECTED_INSTANCE_UNAVAILABLE: wait for the selected instance or call connection_select")
        if len(candidates) == 1:
            return candidates[0]
        if candidates:
            raise ToolError("MULTIPLE_INSTANCES: call connection_status and select an instance using its selection code")
        if any(status.library_status in {"not_open", "opening", "closing", "closed"} for status in self.statuses.values()):
            raise ToolError("STORAGE_NOT_OPEN: open the AstroPhoto panel in ComfyUI to open the library")
        if self.statuses:
            raise ToolError("STORAGE_UNAVAILABLE: open the AstroPhoto panel to check the library error")
        raise ToolError("COMFYUI_NOT_FOUND: start ComfyUI with AstroPhoto or configure --comfy-url")

    async def select_identity(self, identity):
        candidates = await self.discover()
        matches = [url for url in candidates if self.identities.get(url) == identity]
        if len(matches) != 1:
            raise ToolError("INSTANCE_NOT_FOUND: instance changed or is unavailable; call connection_status again")
        self.selected_identity = identity
        self.selected = matches[0]
        return matches[0]

    def binding(self):
        target = active_target.get()
        if target is None:
            raise ToolError("COMFYUI_NOT_FOUND: no target bound to this operation")
        return target

    def current(self):
        return self.binding()[0]
