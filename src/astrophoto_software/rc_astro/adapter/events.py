"""Read bounded CLI replies without blocking cancellation on stdout."""

import json
import logging
import os
import queue
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from astrophoto.nodes.processes import ManagedProcessOptions, start_managed_process

MAXIMUM_REPLY_BYTES = 4 * 1024 * 1024


def run_program_request(
    executable_file_path: Path,
    program_command_arguments: Sequence[str],
    working_directory_path: Path,
    *,
    operation_timeout_seconds: float = 15,
    operation_cancellation_callback: Callable[[], None] | None = None,
    event_received_callback: Callable[[dict], None] | None = None,
) -> dict:
    """Read a discovery document or stream one operation under the host lease.

    Args:
        executable_file_path: Validated program location.
        program_command_arguments: Fixed command and mapped options.
        working_directory_path: Private exchange or installation directory.
        operation_timeout_seconds: Maximum wall time.
        operation_cancellation_callback: Host cancellation checkpoint.
        event_received_callback: Consumer for streamed JSON records.
    """
    managed_process_session = start_managed_process(
        ManagedProcessOptions(
            [str(executable_file_path), *program_command_arguments, "--json"],
            working_directory_path,
            os.environ.copy(),
            has_output_pipe=True,
            should_merge_errors=True,
        )
    )
    response_line_queue: queue.Queue[bytes | None] = queue.Queue()
    operation_deadline_seconds = time.monotonic() + operation_timeout_seconds

    def read_program_output() -> None:
        """Drain the owned pipe until EOF or a protocol limit."""
        try:
            process_output_stream = managed_process_session.process_output_stream
            if process_output_stream is None:
                return
            while process_output_line := process_output_stream.readline(MAXIMUM_REPLY_BYTES + 1):
                response_line_queue.put(process_output_line)
                if len(process_output_line) > MAXIMUM_REPLY_BYTES:
                    break
        finally:
            response_line_queue.put(None)

    output_reader_thread = threading.Thread(target=read_program_output, daemon=True)
    discovery_response_bytes = bytearray()
    has_error_event = False
    try:
        output_reader_thread.start()
        has_reached_end = False
        while not has_reached_end or managed_process_session.read_exit_status() is None:
            if operation_cancellation_callback:
                operation_cancellation_callback()
            if time.monotonic() >= operation_deadline_seconds:
                raise TimeoutError("RC Astro request timed out")
            if has_reached_end:
                time.sleep(0.05)
                continue
            try:
                process_response_line = response_line_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            if process_response_line is None:
                has_reached_end = True
                continue
            if len(discovery_response_bytes) + len(process_response_line) > MAXIMUM_REPLY_BYTES:
                raise ValueError("Oversized RC Astro reply")
            if not event_received_callback:
                discovery_response_bytes.extend(process_response_line)
            elif process_response_line.strip():
                process_event_record = json.loads(process_response_line)
                if not isinstance(process_event_record, dict):
                    raise ValueError("Invalid RC Astro event")
                if process_event_record.get("event") == "warning" and program_command_arguments[0] in ("bxt", "sxt", "nxt"):
                    logging.getLogger(__name__).warning("RC Astro: %s", process_event_record.get("message"))
                has_error_event |= process_event_record.get("event") == "error"
                event_received_callback(process_event_record)
        if managed_process_session.wait_for_exit() or has_error_event:
            raise RuntimeError("RC Astro operation failed. Check product license, model and device.")
        if event_received_callback:
            return {}
        program_discovery_record = json.loads(discovery_response_bytes)
        if not isinstance(program_discovery_record, dict):
            raise ValueError("Invalid RC Astro discovery document")
        return program_discovery_record
    finally:
        try:
            if managed_process_session.read_exit_status() is None:
                managed_process_session.stop_process_tree()
                managed_process_session.wait_for_exit()
            if output_reader_thread.ident is not None:
                output_reader_thread.join(timeout=1)
        finally:
            managed_process_session.close_process_session()
