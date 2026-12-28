"""Serial full-resolution IMAGE exchange with a dedicated Siril process."""

import atexit
import json
import secrets
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, nullcontext
from multiprocessing.connection import Client
from pathlib import Path
from time import perf_counter_ns

import numpy
from astropy.io import fits

from . import session

GRAYSCALE_CHANNEL_COUNT = 1
RGB_CHANNEL_COUNT = 3
SINGLE_IMAGE_BATCH_COUNT = 1
DEFAULT_IMAGE_EXCHANGE_TIMEOUT_SECONDS = 60
WORKER_POLL_INTERVAL_SECONDS = 0.025
WORKER_IDLE_SHUTDOWN_SECONDS = 10.0
WORKER_RESPONSE_METADATA_MAX_BYTES = 4096
WORKER_PIPE_NONCE_BYTES = 16
WORKER_AUTH_KEY_BYTES = 32
WORKER_BOOTSTRAP_IMAGE_SIDE_PIXELS = 16


def _write_fits_input(input_file_path: Path, input_image_pixels: numpy.ndarray) -> None:
    """Write a native HWC frame as monochrome or planar RGB Float32 FITS.

    Args:
        input_file_path: Private worker input.
        input_image_pixels: Decoded HWC frame.
    """
    if input_image_pixels.ndim != 3 or input_image_pixels.shape[-1] not in (1, 3) or input_image_pixels.dtype != numpy.float32:
        raise ValueError("Expected Float32 grayscale or RGB pixels")
    planar_image_pixels = input_image_pixels[..., 0] if input_image_pixels.shape[-1] == 1 else numpy.moveaxis(input_image_pixels, -1, 0)
    input_file_path.unlink(missing_ok=True)
    fits.writeto(input_file_path, numpy.ascontiguousarray(planar_image_pixels))


def _read_fits_output(output_file_path: Path, expected_bhwc_shape: tuple[int, ...]) -> numpy.ndarray:
    """Detach native Float32 pixels before releasing the temporary result.

    Args:
        output_file_path: Siril output owned by this exchange.
        expected_bhwc_shape: Requested batch, height, width and channels.
    """
    try:
        with fits.open(output_file_path, memmap=False) as result_image_hdus:
            result_image_planes = result_image_hdus[0].data
            if result_image_planes is None or result_image_planes.dtype.kind != "f" or result_image_planes.dtype.itemsize != 4:
                raise ValueError("Expected Float32 FITS output")
            result_frame_pixels = (
                result_image_planes[..., None] if result_image_planes.ndim == 2 else numpy.moveaxis(result_image_planes, 0, -1)
            )
            if result_frame_pixels.shape != expected_bhwc_shape[1:]:
                raise ValueError("Unexpected Siril result dimensions")
            return numpy.ascontiguousarray(result_frame_pixels[None], dtype=numpy.float32)
    finally:
        output_file_path.unlink(missing_ok=True)


class SirilImageExchangeAdapter:
    """Serialize native image work through an isolated Siril process."""

    def __init__(self) -> None:
        """Initialize a disconnected bridge with no reusable image."""
        self.worker_request_lock = threading.Lock()
        self.siril_pipe_session = None
        self.worker_exchange_pipe = None
        self.execution_trace_events = {}
        self.cached_input_generation_key = None
        self.worker_idle_timer: threading.Timer | None = None

    def _prepare_fits_image_input(
        self, input_fits_path: Path, input_image_pixels: numpy.ndarray, input_generation_key: object | None
    ) -> bool:
        """Reuse a known generation or write Float32 planes to a new FITS input.

        Args:
            input_fits_path: Session workspace path where the FITS input is stored.
            input_image_pixels: One-batch BHWC Float32 image pixels supplied by the node host.
            input_generation_key: Immutable source-result reference, or None for untracked inputs.

        Returns:
            True when the existing cached FITS input matches the source identity.
        """
        if input_generation_key is not None and self.cached_input_generation_key == input_generation_key:
            return True
        self.cached_input_generation_key = None
        _write_fits_input(input_fits_path, input_image_pixels[0])
        self.cached_input_image_shape = input_image_pixels.shape
        self.cached_input_generation_key = input_generation_key
        return False

    def _close_worker_resources(self) -> None:
        """Discard cached input identity and release the channel and process."""
        self.cached_input_generation_key = None
        if self.worker_exchange_pipe is not None:
            self.worker_exchange_pipe.close()
            self.worker_exchange_pipe = None
        if self.siril_pipe_session is not None:
            self.siril_pipe_session.close_pipe_resources()
            self.siril_pipe_session = None

    def read_idle_session(self) -> tuple[int, Callable[[int], bool]] | None:
        """Advertise the current managed worker without blocking a request."""
        active_pipe_session = self.siril_pipe_session
        active_child_process = active_pipe_session._child_siril_process if active_pipe_session else None
        return (active_child_process.process_execution_generation, self.try_close_idle_session) if active_child_process else None

    def try_close_idle_session(self, expected_session_generation: int) -> bool:
        """Close an unborrowed worker only if its exact generation still owns the channel.

        Args:
            expected_session_generation: Generation captured by the resource manager.
        """
        if not self.worker_request_lock.acquire(blocking=False):
            return False
        try:
            current_session_snapshot = self.read_idle_session()
            if not current_session_snapshot or current_session_snapshot[0] != expected_session_generation or self.worker_idle_timer is None:
                return False
            self.worker_idle_timer.cancel()
            self.worker_idle_timer = None
            self._close_worker_resources()
            return True
        finally:
            self.worker_request_lock.release()

    def close_image_exchange_worker(self) -> None:
        """Close the worker after any in-flight request leaves the lock."""
        with self.worker_request_lock:
            if self.worker_idle_timer is not None:
                self.worker_idle_timer.cancel()
                self.worker_idle_timer = None
            self._close_worker_resources()

    def _schedule_idle_worker_close(self) -> None:
        """Close this worker after an idle interval without interrupting later work."""
        def close_scheduled_idle_worker() -> None:
            """Ignore an obsolete timer after another request has replaced it."""
            with self.worker_request_lock:
                if self.worker_idle_timer is idle_shutdown_timer:
                    self.worker_idle_timer = None
                    self._close_worker_resources()

        idle_shutdown_timer = threading.Timer(WORKER_IDLE_SHUTDOWN_SECONDS, close_scheduled_idle_worker)
        idle_shutdown_timer.daemon = True
        self.worker_idle_timer = idle_shutdown_timer
        idle_shutdown_timer.start()

    def _receive_worker_response(self, remaining_time_callback: Callable[[], float]):
        """Wait for a worker response while honoring cancellation.

        Args:
            remaining_time_callback: Check cancellation and deadline between pipe polls.

        Returns:
            Decoded JSON metadata sent by the Siril-side worker.

        Raises:
            RuntimeError: The worker process exits before sending its response.
        """
        while not self.worker_exchange_pipe.poll(WORKER_POLL_INTERVAL_SECONDS):
            remaining_time_callback()
            if not self.siril_pipe_session.is_process_running():
                raise RuntimeError("Siril exited")
        return json.loads(self.worker_exchange_pipe.recv_bytes(WORKER_RESPONSE_METADATA_MAX_BYTES))

    def _start_worker_process(
        self,
        executable_session_state: tuple[Path, tuple[int, int, int, int]],
        remaining_time_callback: Callable[[], float],
        cancellation_check_callback: Callable[[], None],
    ) -> None:
        """Launch the fixed worker and establish its authenticated connection.

        Args:
            executable_session_state: Validated executable path and identity state for the session.
            remaining_time_callback: Check cancellation and deadline during startup.
            cancellation_check_callback: Cancellation-only checkpoints around the bootstrap batch.
        """
        worker_pipe_nonce = secrets.token_hex(WORKER_PIPE_NONCE_BYTES)
        self.worker_request_sequence = 0
        session_workspace_path = Path(tempfile.mkdtemp(prefix=session.SIRIL_SESSION_DIRECTORY_PREFIX))
        self.siril_pipe_session = session._SirilCommandPipeSession(*executable_session_state, session_workspace_path)
        self.siril_pipe_session.worker_authentication_key = secrets.token_bytes(WORKER_AUTH_KEY_BYTES)
        self.siril_pipe_session.start_siril_process(remaining_time_callback=remaining_time_callback)
        self.execution_trace_events["ready"] = perf_counter_ns()
        self._prepare_fits_image_input(
            session_workspace_path / "blank.fit",
            numpy.zeros((1, WORKER_BOOTSTRAP_IMAGE_SIDE_PIXELS, WORKER_BOOTSTRAP_IMAGE_SIDE_PIXELS, 1), numpy.float32),
            None,
        )
        self.siril_pipe_session.run_command_batch(
            ("load blank.fit",),
            cancellation_check_callback=cancellation_check_callback,
            remaining_time_callback=remaining_time_callback,
        )
        self.execution_trace_events["loaded"] = perf_counter_ns()
        worker_script_path = Path(__file__).with_name("image_worker.py").resolve().as_posix()
        self.siril_pipe_session._write_siril_command(
            f'pyscript -async "{worker_script_path}" {worker_pipe_nonce}',
            remaining_time_callback=remaining_time_callback,
        )
        while True:
            remaining_time_callback()
            try:
                self.worker_exchange_pipe = Client(
                    r"\\.\pipe\astro-" + worker_pipe_nonce,
                    authkey=self.siril_pipe_session.worker_authentication_key,
                )
                break
            except FileNotFoundError:
                if not self.siril_pipe_session.is_process_running():
                    raise RuntimeError("Siril exited before worker startup") from None
                time.sleep(WORKER_POLL_INTERVAL_SECONDS)
        self.worker_process_identity = self._receive_worker_response(remaining_time_callback)
        # After handshake all requests use the authenticated worker channel.
        self.siril_pipe_session._is_worker_channel_active = True
        self.execution_trace_events["connected"] = perf_counter_ns()

    def run_siril_autostretch_exchange(
        self,
        executable_filesystem_path: Path,
        input_image_pixels: numpy.ndarray,
        *,
        shadows_clipping_value: float,
        target_background_value: float | None,
        is_linked_channels: bool,
        operation_cancellation_callback: Callable[[], None],
        input_source_generation_key: object | None = None,
        operation_timeout_seconds: float = DEFAULT_IMAGE_EXCHANGE_TIMEOUT_SECONDS,
    ) -> numpy.ndarray:
        """Execute one Siril autostretch exchange and return detached BHWC Float32 pixels.

        Args:
            executable_filesystem_path: Local validated Siril CLI path used by the worker session.
            input_image_pixels: One-batch BHWC Float32 gray or RGB pixels from the node host.
            shadows_clipping_value: Finite shadows clipping position forwarded to Siril autostretch.
            target_background_value: Optional normalized target background; None selects the diagnostic round trip.
            is_linked_channels: Whether Siril applies linked channel stretching.
            operation_cancellation_callback: Callback polled for cancellation while waiting on locks or worker progress.
            input_source_generation_key: Immutable source-result reference, or None when input reuse is disabled.
            operation_timeout_seconds: Maximum seconds allowed for lock wait and worker exchange.

        Returns:
            Detached BHWC Float32 pixels with the same shape as input_image_pixels.

        Raises:
            ValueError: The input is not one Float32 gray or RGB image or the timeout is invalid.
            RuntimeError: The worker exits, rejects the request, or returns an invalid response.
        """
        if (
            input_image_pixels.ndim != 4
            or input_image_pixels.shape[0] != SINGLE_IMAGE_BATCH_COUNT
            or input_image_pixels.shape[-1] not in (GRAYSCALE_CHANNEL_COUNT, RGB_CHANNEL_COUNT)
            or input_image_pixels.dtype != numpy.float32
            or not input_image_pixels.size
        ):
            raise ValueError("Expected one Float32 gray or RGB image")
        stretch_command_tokens = ("autostretch",) + (("-linked",) if is_linked_channels else ())
        return self.run_frame_exchange(
            executable_filesystem_path,
            lambda: nullcontext(input_image_pixels),
            (stretch_command_tokens + (repr(float(shadows_clipping_value)), repr(target_background_value)),)
            if target_background_value is not None
            else (),
            operation_cancellation_callback,
            input_source_generation_key,
            operation_timeout_seconds,
        )

    def run_frame_exchange(
        self,
        executable_filesystem_path: Path,
        batch_scope_callback: Callable[[], AbstractContextManager[numpy.ndarray]],
        frame_operation_commands: tuple[tuple[str, ...], ...],
        operation_cancellation_callback: Callable[[], None],
        input_source_generation_key: object | None,
        operation_timeout_seconds: float,
        *,
        channel_scopes_callback: Callable[[], Iterator[AbstractContextManager[numpy.ndarray]]] | None = None,
        exchange_directory_path: Path | None = None,
    ) -> numpy.ndarray:
        """Reuse the leased input across edits and return detached FITS pixels.

        Args:
            executable_filesystem_path: Configured Siril CLI.
            batch_scope_callback: Borrow one Float32 BHWC frame on a cache miss.
            frame_operation_commands: Commands assembled by the trusted node.
            operation_cancellation_callback: Interrupt checkpoint.
            input_source_generation_key: Immutable publication or None.
            operation_timeout_seconds: Exchange deadline.
            channel_scopes_callback: Ordered monochrome input scopes for composition.
            exchange_directory_path: Private per-execution directory supplied by a file-backed node.
        """
        operation_timeout_seconds = session._validate_finite_timeout_seconds(operation_timeout_seconds)
        remaining_time_callback = session.create_remaining_time_callback(operation_cancellation_callback, operation_timeout_seconds)
        operation_start_time_ns = perf_counter_ns()
        session.acquire_operation_lock(self.worker_request_lock, WORKER_POLL_INTERVAL_SECONDS, remaining_time_callback)
        try:
            if self.worker_idle_timer is not None:
                self.worker_idle_timer.cancel()
                self.worker_idle_timer = None
            self.execution_trace_events = {
                "start": operation_start_time_ns,
                "lock": perf_counter_ns(),
            }
            executable_session_state = session._resolve_executable_state(executable_filesystem_path)
            if (
                self.siril_pipe_session is None
                or not self.siril_pipe_session.has_matching_executable_state(*executable_session_state)
                or not self.siril_pipe_session.is_process_running()
            ):
                self._close_worker_resources()
                self._start_worker_process(
                    executable_session_state,
                    remaining_time_callback,
                    operation_cancellation_callback,
                )
            self.worker_request_sequence += 1
            self.execution_trace_events.update(
                pid=self.siril_pipe_session._child_siril_process.managed_process_id,
                seq=self.worker_request_sequence,
                worker=self.worker_process_identity,
                prepare=perf_counter_ns(),
            )
            worker_directory_path = exchange_directory_path or self.siril_pipe_session.workspace_directory_path
            if exchange_directory_path:
                self.cached_input_generation_key = None
                input_source_generation_key = None
            self.execution_trace_events["mapped"] = perf_counter_ns()
            has_cached_input = input_source_generation_key is not None and self.cached_input_generation_key == input_source_generation_key
            if channel_scopes_callback is not None:
                channel_file_paths = tuple(
                    worker_directory_path / f"channel{channel_position_index}.fit" for channel_position_index in range(RGB_CHANNEL_COUNT)
                )
                if not has_cached_input:
                    self.cached_input_generation_key = None
                    expected_channel_shape = None
                    for channel_file_path, channel_pixel_scope in zip(channel_file_paths, channel_scopes_callback(), strict=True):
                        with channel_pixel_scope as channel_image_pixels:
                            if channel_image_pixels.shape[-1] != GRAYSCALE_CHANNEL_COUNT:
                                raise ValueError("RGB composition requires three monochrome images")
                            if expected_channel_shape is not None and expected_channel_shape != channel_image_pixels.shape:
                                raise ValueError("RGB channel dimensions differ")
                            expected_channel_shape = channel_image_pixels.shape
                            _write_fits_input(channel_file_path, channel_image_pixels)
                        del channel_image_pixels
                        remaining_time_callback()
                    self.cached_input_image_shape = (1, *expected_channel_shape[:2], RGB_CHANNEL_COUNT)
                    self.cached_input_generation_key = input_source_generation_key
                self.execution_trace_events["input_bytes"] = sum(
                    channel_file_path.stat().st_size for channel_file_path in channel_file_paths
                )
            else:
                input_fits_filesystem_path = worker_directory_path / "input.fit"
                if not has_cached_input:
                    with batch_scope_callback() as input_image_pixels:
                        self._prepare_fits_image_input(input_fits_filesystem_path, input_image_pixels, input_source_generation_key)
                    del input_image_pixels
                self.execution_trace_events["input_bytes"] = input_fits_filesystem_path.stat().st_size
            self.execution_trace_events["cache_hit"] = has_cached_input
            remaining_time_callback()
            self.execution_trace_events["send"] = perf_counter_ns()
            self.worker_exchange_pipe.send_bytes(
                json.dumps(
                    [
                        self.worker_request_sequence,
                        frame_operation_commands,
                        channel_scopes_callback is not None,
                        exchange_directory_path.as_posix() if exchange_directory_path else None,
                    ],
                    allow_nan=False,
                ).encode()
            )
            response_sequence_number, worker_stage_timestamps_ns = self._receive_worker_response(remaining_time_callback)
            self.execution_trace_events.update(received=perf_counter_ns(), stages=worker_stage_timestamps_ns)
            if response_sequence_number != self.worker_request_sequence or not isinstance(worker_stage_timestamps_ns, list):
                raise RuntimeError(f"Siril worker failed: {worker_stage_timestamps_ns}")
            result_fits_filesystem_path = worker_directory_path / f"result{self.worker_request_sequence}.fit"
            self.execution_trace_events["output_bytes"] = result_fits_filesystem_path.stat().st_size
            self.execution_trace_events["map_start"] = perf_counter_ns()
            decoded_result_pixels = _read_fits_output(result_fits_filesystem_path, self.cached_input_image_shape)
            self.execution_trace_events["map_end"] = perf_counter_ns()
            remaining_time_callback()
            return decoded_result_pixels
        except BaseException:
            self._close_worker_resources()
            raise
        finally:
            self.execution_trace_events["end"] = perf_counter_ns()
            try:
                if self.siril_pipe_session is not None:
                    try:
                        self._schedule_idle_worker_close()
                    except RuntimeError:
                        self._close_worker_resources()
            finally:
                self.worker_request_lock.release()


siril_image_exchange_adapter = SirilImageExchangeAdapter()
atexit.register(siril_image_exchange_adapter.close_image_exchange_worker)
