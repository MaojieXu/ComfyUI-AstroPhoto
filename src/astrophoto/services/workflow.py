"""Route MCP worker calls to exactly one live ComfyUI client."""

from collections.abc import Callable
from concurrent.futures import Future
from itertools import count
from threading import Lock

from ..core.config.mcp import WORKFLOW_TIMEOUT_SECONDS
from ..schemas.common import InputModel
from ..schemas.workflow import Reply, Result


class WorkflowBridge:
    def __init__(self, send: Callable[[str, dict[str, object], str], None], online: Callable[[str], bool]) -> None:
        self._send = send
        self._online = online
        self._clients: set[str] = set()
        self._ids = count(1)
        self._pending: dict[int, tuple[str, Future[Result]]] = {}
        self._lock = Lock()
        self._closed = False

    def register(self, client_id: str) -> None:
        with self._lock:
            if not self._closed and self._online(client_id):
                self._clients.add(client_id)

    def reply(self, reply: Reply) -> None:
        with self._lock:
            waiting = self._pending.get(reply.request_id)
            if waiting and waiting[0] == reply.client_id and not waiting[1].done():
                waiting[1].set_result(reply.result)

    def call(self, operation: str, params: InputModel) -> Result:
        args = params.model_dump(mode="json", by_alias=True, exclude_unset=True)
        client = args.pop("client_id", None)
        future: Future[Result] = Future()
        with self._lock:
            self._clients = {sid for sid in self._clients if self._online(sid)}
            if self._closed or not self._clients:
                return Result(ok=False, error="FRONTEND_OFFLINE")
            if client is None and len(self._clients) == 1:
                client = next(iter(self._clients))
            if client not in self._clients:
                return Result(ok=False, error="SELECT_CLIENT", data={"clients": [sid for sid in sorted(self._clients)]})
            key = next(self._ids)
            self._pending[key] = (client, future)
        try:
            self._send("astrophoto.workflow", {"request_id": key, "operation": operation, "arguments": args}, client)
            return future.result(timeout=WORKFLOW_TIMEOUT_SECONDS)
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
