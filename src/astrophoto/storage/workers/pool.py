"""Exchange framed JSON with private Python subprocesses, never shipping pixel arrays."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from contextlib import AbstractContextManager, nullcontext
from collections.abc import Callable
from pathlib import Path
from threading import BoundedSemaphore, Lock
from uuid import uuid4

from ...nodes.processes import ManagedProcessOptions, ManagedProcessSession, start_managed_process
from ...core.json_codec import decode_json_object

_MAX_WORKER_MESSAGE_BYTES = 4 * 1024 * 1024


def write_worker_message(worker_output_stream, worker_message_payload: dict) -> None:
    """Write one UTF-8 line with a fixed local IPC limit.

    Args:
        worker_output_stream: Private pipe, independent of the desktop console.
        worker_message_payload: Metadata and receipt fields.
    """
    encoded_message_bytes = json.dumps(worker_message_payload, allow_nan=False, separators=(",",":")).encode("utf-8")
    if len(encoded_message_bytes) > _MAX_WORKER_MESSAGE_BYTES:
        raise ValueError("Worker message too large")
    worker_output_stream.write(encoded_message_bytes + b"\n")
    worker_output_stream.flush()


def read_worker_message(worker_input_stream) -> dict:
    """Read exactly one complete message or fail the operation on a broken channel.

    Args:
        worker_input_stream: Connected input end of the private pipe.
    """
    encoded_message_bytes = worker_input_stream.readline(_MAX_WORKER_MESSAGE_BYTES+1)
    if not encoded_message_bytes.endswith(b"\n"):
        raise BrokenPipeError("Storage worker exited or sent an incomplete message")
    return decode_json_object(encoded_message_bytes)


def _start_storage_worker() -> ManagedProcessSession:
    """Use the host interpreter and installed package without booting the ComfyUI launcher."""
    source_package_root = Path(__file__).resolve().parents[3]
    worker_environment_keys = {"systemroot","windir","path","pathext","temp","tmp","localappdata","userprofile","appdata","programdata"}
    worker_environment_by_key = {environment_key_name: environment_text_value for environment_key_name, environment_text_value in os.environ.items()
                                 if environment_key_name.lower() in worker_environment_keys}
    return start_managed_process(ManagedProcessOptions(
        [sys.executable, "-E", "-u", "-m", "astrophoto.services.storage.worker"],
        source_package_root,worker_environment_by_key,has_input_pipe=True,has_output_pipe=True,
    ))


def _close_storage_worker(storage_worker_process: ManagedProcessSession) -> None:
    """Release a single owned child even if it stopped acknowledging commands.

    Args:
        storage_worker_process: Process launched by this pool.
    """
    try:
        storage_worker_process.process_input_stream.close()
    except OSError:
        pass
    try:
        storage_worker_process.wait_for_exit(3)
    except subprocess.TimeoutExpired:
        storage_worker_process.stop_process_tree()
        storage_worker_process.wait_for_exit()
    finally:
        storage_worker_process.close_process_session()


class StorageWorkerPool:
    """Reuse a bounded set of children for the lifetime of one admitted job."""

    def __init__(self, media_operation_id: int, maximum_worker_count: int) -> None:
        """Allocate no process until the first file needs preparation.

        Args:
            media_operation_id: Durable job owning this private set of pipes.
            maximum_worker_count: Process cap within the job's CPU budget.
        """
        self.media_operation_id = media_operation_id
        self.worker_admission_slots = BoundedSemaphore(maximum_worker_count)
        self._worker_pool_lock = Lock()
        self._idle_worker_sessions: list[ManagedProcessSession] = []

    def read_idle_session(self) -> tuple[int,Callable[[int],bool]] | None:
        """Expose an idle generation without racing a fresh borrower."""
        with self._worker_pool_lock:
            if not self._idle_worker_sessions:
                return None
            return self._idle_worker_sessions[-1].process_execution_generation,self.try_close_idle_session

    def try_close_idle_session(self, expected_session_generation: int) -> bool:
        """Detach a still-idle worker before waiting for its exit.

        Args:
            expected_session_generation: Child generation selected by the pressure handler.
        """
        if not self._worker_pool_lock.acquire(blocking=False):
            return False
        try:
            if not self._idle_worker_sessions or self._idle_worker_sessions[-1].process_execution_generation!=expected_session_generation:
                return False
            idle_worker_session=self._idle_worker_sessions.pop()
        finally:
            self._worker_pool_lock.release()
        _close_storage_worker(idle_worker_session)
        return True

    def run_storage_request(
        self, worker_request_payload: dict, worker_grant_callback: Callable[[str,int],None],
        worker_scope_provider: Callable[[int|None], AbstractContextManager],
        reclaimable_worker_provider: Callable[[ManagedProcessSession],AbstractContextManager]|None=None,
    ) -> dict:
        """Authorize memory and exact writes between a request and its matching receipt.

        Args:
            worker_request_payload: One checked local file action.
            worker_grant_callback: Parent-side admission for each resource charge.
            worker_scope_provider: Reserve CPU and cold-start headroom before opening a pipe.
            reclaimable_worker_provider: Bounded interruptible interval before the first output grant.
        """
        with self.worker_admission_slots:
            while True:
                # Idle children stay reclaimable while this request is waiting for CPU or memory.
                with self._worker_pool_lock:
                    candidate_worker_session=self._idle_worker_sessions[-1] if self._idle_worker_sessions else None
                with worker_scope_provider(candidate_worker_session.process_execution_generation if candidate_worker_session else None):
                    with self._worker_pool_lock:
                        if candidate_worker_session is not (self._idle_worker_sessions[-1] if self._idle_worker_sessions else None):
                            continue
                        storage_worker_process = self._idle_worker_sessions.pop() if candidate_worker_session else None
                    if storage_worker_process is None:
                        storage_worker_process = _start_storage_worker()
                    worker_request_id = f"{self.media_operation_id}-{uuid4().hex}"
                    try:
                        write_worker_message(storage_worker_process.process_input_stream,{"id":worker_request_id,"request":worker_request_payload})
                        is_compute_pending=False
                        has_output_grant=False
                        while True:
                            with (reclaimable_worker_provider(storage_worker_process)
                                  if is_compute_pending and reclaimable_worker_provider else nullcontext()):
                                worker_reply_payload = read_worker_message(storage_worker_process.process_output_stream)
                            if worker_reply_payload.get("id") != worker_request_id:
                                raise ValueError("Worker receipt mismatch")
                            if "grant" not in worker_reply_payload:
                                return worker_reply_payload
                            has_output_grant |= worker_reply_payload["grant"]=="write"
                            is_compute_pending=worker_reply_payload["grant"]=="memory" and not has_output_grant
                            worker_grant_callback(worker_reply_payload["grant"],worker_reply_payload["bytes"])
                            write_worker_message(storage_worker_process.process_input_stream,{"id":worker_request_id,"approved":True})
                    except BaseException:
                        failed_worker_session,storage_worker_process=storage_worker_process,None
                        _close_storage_worker(failed_worker_session)
                        raise
                    finally:
                        if storage_worker_process:
                            with self._worker_pool_lock:
                                self._idle_worker_sessions.append(storage_worker_process)

    def close_storage_workers(self) -> None:
        """Close the operation's pipes after all submitted file requests have drained."""
        with self._worker_pool_lock:
            retiring_worker_sessions,self._idle_worker_sessions=self._idle_worker_sessions,[]
        for retiring_worker_session in retiring_worker_sessions:
            _close_storage_worker(retiring_worker_session)
