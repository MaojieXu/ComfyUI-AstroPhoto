"""Serialize requests to a private, reusable PixInsight automation instance."""

import atexit
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from astrophoto.nodes.processes import ManagedProcessOptions, start_managed_process

WORKER_STOP_TIMEOUT_SECONDS = 2.0
WORKER_POLL_INTERVAL_SECONDS = 0.01
WORKER_SCRIPT_FILES = ("request_worker.js", "image_exchange.jsh", "native_processes.jsh")


@dataclass(frozen=True)
class PixInsightRuntimeSettings:
    """Keep the launch mode and deadlines stable for a worker's entire lifetime."""

    is_background_enabled: bool = True
    idle_timeout_seconds: int = 60
    startup_timeout_seconds: int = 90
    operation_timeout_seconds: int = 300


DEFAULT_WORKER_SETTINGS = PixInsightRuntimeSettings()


class PixInsightProcessSession:
    """Own a fresh IPC directory and the single process launched to serve it."""

    def __init__(
        self,
        executable_filesystem_path: Path,
        operation_cancellation_callback: Callable[[], None],
        worker_runtime_settings: PixInsightRuntimeSettings,
    ) -> None:
        """Start the installed PJSR worker and verify its PID before sending any paths.

        Args:
            executable_filesystem_path: Validated PixInsight application.
            operation_cancellation_callback: Interrupt checkpoint while waiting for startup.
            worker_runtime_settings: Validated options captured when this worker was requested.
        """
        self.executable_filesystem_path = executable_filesystem_path
        self.worker_runtime_settings = worker_runtime_settings
        self.worker_request_number = 0
        self.worker_exchange_directory = tempfile.TemporaryDirectory(prefix="astrophoto-pixinsight-")
        self.exchange_directory_path = Path(self.worker_exchange_directory.name)
        try:
            script_directory_path = Path(__file__).parent / "scripts"
            for worker_script_name in WORKER_SCRIPT_FILES:
                shutil.copyfile(script_directory_path / worker_script_name, self.exchange_directory_path / worker_script_name)
            worker_script_path = self.exchange_directory_path / "request_worker.js"
            worker_launch_environment = os.environ.copy()
            if worker_runtime_settings.is_background_enabled:
                # Qt can show its main window after STARTUPINFO has been applied.
                worker_launch_environment["QT_QPA_PLATFORM"] = "offscreen"
            else:
                worker_launch_environment.pop("QT_QPA_PLATFORM", None)
            self.worker_host_process = start_managed_process(ManagedProcessOptions(
                [
                    str(executable_filesystem_path),
                    "-n",
                    "--automation-mode",
                    "--no-startup-scripts",
                    "--force-exit",
                    f"-r={worker_script_path.as_posix()}",
                ],
                self.exchange_directory_path,
                worker_launch_environment,
                is_window_hidden=worker_runtime_settings.is_background_enabled,
            ))
        except BaseException:
            self.worker_exchange_directory.cleanup()
            raise
        try:
            worker_startup_receipt = self._read_worker_receipt(
                "ready", worker_runtime_settings.startup_timeout_seconds, operation_cancellation_callback
            )
            if worker_startup_receipt.get("available") is not True:
                raise RuntimeError("PixInsight worker initialization failed")
        except BaseException:
            self.close_worker_session()
            raise

    def _read_worker_receipt(
        self, receipt_file_stem: str, wait_timeout_seconds: float, operation_cancellation_callback: Callable[[], None]
    ) -> dict[str, object]:
        """Consume a completed response only from this session's worker.

        Args:
            receipt_file_stem: Ready signal or numbered result.
            wait_timeout_seconds: Maximum wall time for this handoff.
            operation_cancellation_callback: Checkpoint for interruption or node removal.

        Returns:
            Decoded response from the owned process.

        Raises:
            RuntimeError: Worker stopped or returned an unrelated receipt.
            TimeoutError: No response arrived before the deadline.
        """
        response_file_path = self.exchange_directory_path / f"{receipt_file_stem}.json"
        response_deadline_seconds = time.monotonic() + wait_timeout_seconds
        while not response_file_path.exists():
            operation_cancellation_callback()
            if self.worker_host_process.read_exit_status() is not None:
                raise RuntimeError("PixInsight exited before returning the result")
            if time.monotonic() >= response_deadline_seconds:
                raise TimeoutError("PixInsight did not respond in time")
            time.sleep(WORKER_POLL_INTERVAL_SECONDS)
        worker_response_fields = json.loads(response_file_path.read_text(encoding="utf-8-sig"))
        response_file_path.unlink()
        if not isinstance(worker_response_fields, dict) or str(worker_response_fields.get("pid")) != str(self.worker_host_process.managed_process_id):
            raise RuntimeError("Unexpected PixInsight instance")
        return worker_response_fields

    def run_native_process(self, frame_execution_request: dict[str, object], operation_cancellation_callback: Callable[[], None]) -> None:
        """Publish a complete request atomically and wait for the matching response.

        Args:
            frame_execution_request: Native parameters and leased NPY file descriptors.
            operation_cancellation_callback: SDK checkpoint while waiting for the result.

        Raises:
            RuntimeError: Native processing failed or the request number did not match.
        """
        self.worker_request_number += 1
        request_file_path = self.exchange_directory_path / f"request-{self.worker_request_number}.json"
        pending_request_path = request_file_path.with_suffix(".pending")
        pending_request_path.write_text(
            json.dumps(
                frame_execution_request
                | {
                    "pid": self.worker_host_process.managed_process_id,
                    "number": self.worker_request_number,
                    "idleTimeoutSeconds": self.worker_runtime_settings.idle_timeout_seconds,
                },
                allow_nan=False,
            ),
            encoding="ascii",
        )
        pending_request_path.rename(request_file_path)
        worker_result_receipt = self._read_worker_receipt(
            f"result-{self.worker_request_number}", self.worker_runtime_settings.operation_timeout_seconds, operation_cancellation_callback
        )
        if worker_result_receipt.get("number") != self.worker_request_number:
            raise RuntimeError("Unexpected PixInsight request number")
        if worker_result_receipt.get("ok") is not True:
            raise RuntimeError(
                f"PixInsight failed during {worker_result_receipt.get('stage')} "
                f"({worker_result_receipt.get('error')}, line {worker_result_receipt.get('line')}): "
                f"{worker_result_receipt.get('message', '')}"
            )
        request_file_path.unlink()

    def close_worker_session(self) -> None:
        """Stop only the owned process and wait for its file handles before cleanup."""
        if self.worker_host_process.read_exit_status() is None:
            with suppress(OSError):
                (self.exchange_directory_path / "stop").touch()
            try:
                self.worker_host_process.wait_for_exit(WORKER_STOP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                self.worker_host_process.stop_process_tree()
                self.worker_host_process.wait_for_exit()
        self.worker_host_process.close_process_session()
        self.worker_exchange_directory.cleanup()


class PixInsightSessionManager:
    """Keep only one private process alive while nodes are using PixInsight."""

    def __init__(self) -> None:
        """Initialize serialization without starting the application."""
        self.session_access_lock = threading.Lock()
        self.active_worker_session: PixInsightProcessSession | None = None
        self.worker_idle_timer: threading.Timer | None = None
        self.worker_runtime_settings = DEFAULT_WORKER_SETTINGS

    def read_idle_session(self) -> tuple[int, Callable[[int], bool]] | None:
        """Return the current generation for pre-admission and idle inspection."""
        worker_session_snapshot = self.active_worker_session
        if worker_session_snapshot is None:
            return None
        return worker_session_snapshot.worker_host_process.process_execution_generation,self.try_close_idle_session

    def try_close_idle_session(self,expected_session_generation: int) -> bool:
        """Retire the expected generation only while no operation holds its lock.

        Args:
            expected_session_generation: Session generation first seen by the manager.
        """
        if not self.session_access_lock.acquire(blocking=False):
            return False
        try:
            current_session_snapshot=self.read_idle_session()
            if not current_session_snapshot or current_session_snapshot[0]!=expected_session_generation or self.worker_idle_timer is None:
                return False
            self._release_worker_session()
            return True
        finally:
            self.session_access_lock.release()

    def apply_runtime_settings(self, setting_values_by_id: Mapping[str, bool | int]) -> None:
        """Publish one immutable snapshot without interrupting a running request.

        Args:
            setting_values_by_id: Complete validated settings from the software registry.
        """
        self.worker_runtime_settings = PixInsightRuntimeSettings(
            is_background_enabled=bool(setting_values_by_id["background_enabled"]),
            idle_timeout_seconds=setting_values_by_id["idle_timeout_seconds"],
            startup_timeout_seconds=setting_values_by_id["startup_timeout_seconds"],
            operation_timeout_seconds=setting_values_by_id["operation_timeout_seconds"],
        )

    def _release_worker_session(self) -> None:
        """Release the worker while holding the session lock."""
        if self.worker_idle_timer is not None:
            self.worker_idle_timer.cancel()
            self.worker_idle_timer = None
        if self.active_worker_session is not None:
            self.active_worker_session.close_worker_session()
            self.active_worker_session = None

    def _close_idle_session(self) -> None:
        """Ignore timers superseded by a new request."""
        with self.session_access_lock:
            if self.worker_idle_timer is threading.current_thread():
                self._release_worker_session()

    def shutdown_pixinsight_session(self) -> None:
        """Drain the current operation on program replacement or shutdown."""
        with self.session_access_lock:
            self._release_worker_session()

    def run_pixinsight_request(
        self,
        executable_filesystem_path: Path,
        frame_execution_request: dict[str, object],
        operation_cancellation_callback: Callable[[], None],
    ) -> None:
        """Reuse the worker until inactivity or an interrupted write.

        Args:
            executable_filesystem_path: Program associated with this node execution.
            frame_execution_request: Port descriptors and the requested native process.
            operation_cancellation_callback: Interrupt checkpoint while queued or processing.
        """
        while not self.session_access_lock.acquire(timeout=WORKER_POLL_INTERVAL_SECONDS):
            operation_cancellation_callback()
        try:
            operation_cancellation_callback()
            requested_worker_settings = self.worker_runtime_settings
            if self.worker_idle_timer is not None:
                self.worker_idle_timer.cancel()
                self.worker_idle_timer = None
            if self.active_worker_session is not None and (
                self.active_worker_session.executable_filesystem_path != executable_filesystem_path
                or self.active_worker_session.worker_runtime_settings != requested_worker_settings
                or self.active_worker_session.worker_host_process.read_exit_status() is not None
            ):
                self._release_worker_session()
            if self.active_worker_session is None:
                self.active_worker_session = PixInsightProcessSession(
                    executable_filesystem_path, operation_cancellation_callback, requested_worker_settings
                )
            try:
                operation_cancellation_callback()
                self.active_worker_session.run_native_process(frame_execution_request, operation_cancellation_callback)
            except BaseException:
                self._release_worker_session()
                raise
            self.worker_idle_timer = threading.Timer(requested_worker_settings.idle_timeout_seconds, self._close_idle_session)
            self.worker_idle_timer.daemon = True
            self.worker_idle_timer.start()
        finally:
            self.session_access_lock.release()


pixinsight_session_manager = PixInsightSessionManager()
atexit.register(pixinsight_session_manager.shutdown_pixinsight_session)
