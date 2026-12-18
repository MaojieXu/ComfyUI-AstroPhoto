"""Short-lived display history for MCP tool calls, scoped to one listener."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Lock

from fastmcp.server.middleware import Middleware

from ..core.config.mcp import ACTIVITY_DEBOUNCE_SECONDS, MAX_CLIENTS, RETENTION
from ..schemas.status import ClientActivity


@dataclass
class _Activity:
    last_seen: datetime
    calls: int = 0


class ClientActivities(Middleware):
    """Calls run on the host loop. HTTP snapshots may run on a worker."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._recent: dict[str | None, _Activity] = {}
        self._closed = False
        self.notify: Callable[[], None] | None = None
        self._pending: asyncio.TimerHandle | None = None

    def _prune(self, now: datetime) -> None:
        for name, item in list(self._recent.items()):
            if not item.calls and now - item.last_seen >= RETENTION:
                del self._recent[name]

    def snapshot(self) -> list[ClientActivity]:
        with self._lock:
            self._prune(datetime.now(UTC))
            return [
                ClientActivity(name=name, last_seen=item.last_seen, active=item.calls > 0) for name, item in reversed(self._recent.items())
            ]

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._recent.clear()
        if self._pending:
            self._pending.cancel()
            self._pending = None

    def _emit(self) -> None:
        self._pending = None
        if self.notify and not self._closed:
            self.notify()

    def _update(self, name: str | None, delta: int) -> bool:
        with self._lock:
            if self._closed:
                return False
            now = datetime.now(UTC)
            self._prune(now)
            item = self._recent.pop(name, None)
            if item is None:
                if delta < 0:
                    return False
                if len(self._recent) >= MAX_CLIENTS:
                    for key, previous in self._recent.items():
                        if not previous.calls:
                            del self._recent[key]
                            break
                    else:
                        return False
                item = _Activity(now)
            item.calls += delta
            item.last_seen = now
            self._recent[name] = item
        if self.notify and self._pending is None:
            self._pending = asyncio.get_running_loop().call_later(ACTIVITY_DEBOUNCE_SECONDS, self._emit)
        return True

    async def on_call_tool(self, context, call_next):
        ctx = context.fastmcp_context
        request = ctx.request_context if ctx is not None else None
        params = request.session.client_params if request is not None else None
        # Names are display groups only, never identities for authorization.
        name = (params.client_info.name.strip() or None) if params else None
        tracked = self._update(name, 1)
        try:
            return await call_next(context)
        finally:
            if tracked:
                self._update(name, -1)
