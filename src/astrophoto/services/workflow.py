"""Route MCP worker calls to exactly one live ComfyUI client."""

from collections.abc import Callable
from concurrent.futures import Future
from itertools import count
from secrets import randbits
from threading import Lock

from ..core.config.mcp import WORKFLOW_TIMEOUT_SECONDS
from ..schemas.common import InputModel
from ..schemas.workflow import Reply, Result


class WorkflowBridge:
    def __init__(self, send: Callable[[str, dict[str, object], str], None], online: Callable[[str], bool]) -> None:
        self._send = send
        self._online = online
        self._clients: dict[str, int] = {}
        # Avoid replaying the same public page and canvas numbers after a host restart.
        self._public_ids = count(1 + randbits(26))
        self._canvases: dict[int, tuple[str, int]] = {}
        self._ids = count(1)
        self._pending: dict[int, tuple[str, Future[Result]]] = {}
        self._lock = Lock()
        self._closed = False

    def register(self, client_id: str) -> None:
        with self._lock:
            if not self._closed and self._online(client_id) and client_id not in self._clients:
                self._clients[client_id] = next(self._public_ids)

    def _project(self, client: str, operation: str, result: Result) -> Result:
        # Keep host graph JSON opaque. Only the tab summaries carry bridge IDs.
        if not result.ok:
            return result
        data = result.data
        rows = data.get("workflows") if operation == "list_canvas" else [data]
        if not isinstance(rows, list):
            return result
        known = {native: key for key, (sid, native) in self._canvases.items() if sid == client}
        field = "closed" if operation == "close_workflow" else "canvas_id"
        for row in rows:
            if not isinstance(row, dict):
                continue
            native = row.get(field)
            if type(native) is not int:
                continue
            key = known.pop(native, None)
            if key is None:
                key = next(self._public_ids)
                self._canvases[key] = (client, native)
            row[field] = key
            if field == "closed":
                self._canvases.pop(key)
        if operation == "list_canvas":
            for stale in known.values():
                del self._canvases[stale]
        return result

    def reply(self, reply: Reply) -> None:
        with self._lock:
            waiting = self._pending.get(reply.request_id)
            if waiting and waiting[0] == reply.client_id and not waiting[1].done():
                waiting[1].set_result(reply.result)

    def call(self, operation: str, params: InputModel) -> Result:
        args = params.model_dump(mode="json", by_alias=True, exclude_unset=True)
        page = args.pop("client_id", None)
        future: Future[Result] = Future()
        with self._lock:
            for sid in list(self._clients):
                if not self._online(sid):
                    del self._clients[sid]
                    self._canvases = {k: v for k, v in self._canvases.items() if v[0] != sid}
            if self._closed or not self._clients:
                return Result(ok=False, error="FRONTEND_OFFLINE")
            if page is None and len(self._clients) == 1:
                page = next(iter(self._clients.values()))
            client = next((sid for sid, number in self._clients.items() if number == page), None)
            if client is None:
                return Result(ok=False, error="SELECT_CLIENT", data={"clients": [n for n in self._clients.values()]})
            if "canvas_id" in args:
                canvas = self._canvases.get(args["canvas_id"])
                if canvas is None or canvas[0] != client:
                    return Result(ok=False, error="CANVAS_NOT_FOUND")
                args["canvas_id"] = canvas[1]
            key = next(self._ids)
            self._pending[key] = (client, future)
        try:
            self._send("astrophoto.workflow", {"request_id": key, "operation": operation, "arguments": args}, client)
            result = future.result(timeout=WORKFLOW_TIMEOUT_SECONDS)
            with self._lock:
                return self._project(client, operation, result)
        except TimeoutError:
            return Result(ok=False, error="RESULT_UNCONFIRMED")
        finally:
            with self._lock:
                del self._pending[key]

    def close(self) -> None:
        with self._lock:
            self._closed = True
            for _, future in self._pending.values():
                if not future.done():
                    future.set_result(Result(ok=False, error="RESULT_UNCONFIRMED"))
