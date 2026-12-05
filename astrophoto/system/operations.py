"""Schedule operation attempts and preserve the submitting request context."""

from concurrent.futures import Executor
from contextvars import copy_context
from threading import Lock


class OperationScheduler:
    def __init__(self, executor: Executor, run, closing):
        self._executor = executor
        self._run = run
        self._closing = closing
        self._scheduled: set[str] = set()
        self._retries = {}
        self._lock = Lock()

    def submit(self, operation_id: str, *, retry=False) -> None:
        context = copy_context()
        with self._lock:
            if operation_id in self._scheduled:
                if retry:
                    self._retries[operation_id] = context
                return
            self._scheduled.add(operation_id)
            try:
                future = self._executor.submit(context.run, self._run, operation_id)
            except RuntimeError:
                self._scheduled.discard(operation_id)
                raise
        future.add_done_callback(lambda _future: self._done(operation_id))

    def _done(self, operation_id: str) -> None:
        with self._lock:
            self._scheduled.discard(operation_id)
            retry = self._retries.pop(operation_id, None)
        if retry is not None and not self._closing.is_set():
            retry.run(self.submit, operation_id)
