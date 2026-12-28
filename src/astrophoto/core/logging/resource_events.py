"""Write bounded, scalar-only resource diagnostics independently of application logging."""

import json
import queue
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from ..filesystem.paths import resolve_checked_path
from .processors import write_fallback_message
from .session import prune_closed_logs

_RESOURCE_LOG_SEGMENT_BYTES = 4 * 1024**2
_RESOURCE_LOG_SEGMENT_COUNT = 8
_RESOURCE_LOG_PATTERN = re.compile(r"resources-(\d{8}T\d{6}Z)-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}(?:\.\d+)?\.jsonl")


class ResourceEventWriter:
    """One nonblocking producer queue per application with a single disk writer."""

    def __init__(self, application_runtime_id: str) -> None:
        """Prepare an inactive diagnostic stream.

        Args:
            application_runtime_id: Trusted application UUID.
        """
        self.application_runtime_id = str(UUID(application_runtime_id))
        self.is_tracing_enabled = False
        self.is_writer_available = False
        self.dropped_event_count = 0
        self.resource_event_sequence = 0
        self._pending_drop_count = 0
        self._resource_event_queue = queue.Queue(maxsize=4096)
        self._resource_writer_thread = None
        self._writer_shutdown_event = threading.Event()

    def start_event_writer(self, runtime_log_dir: Path) -> None:
        """Use the already initialized, protected session log directory.

        Args:
            runtime_log_dir: Directory owned by this instance.
        """
        if self._resource_writer_thread:
            return
        self._resource_writer_thread = threading.Thread(target=self._write_resource_events, args=(runtime_log_dir,), daemon=True)
        self.is_writer_available = True
        self._resource_writer_thread.start()

    def record_resource_event(self, resource_event_name: str, **resource_event_attributes: object) -> None:
        """Queue only known fields while holding the registry serialization lock.

        Args:
            resource_event_name: Internal event identifier.
            resource_event_attributes: Scalar lifecycle evidence.
        """
        self.resource_event_sequence += 1
        if not self.is_tracing_enabled:
            return
        if self._pending_drop_count and not self._resource_event_queue.full():
            self._resource_event_queue.put_nowait((self.resource_event_sequence, "resource.diagnostic.dropped", {"count": self._pending_drop_count}, datetime.now(UTC)))
            self._pending_drop_count = 0
            self.resource_event_sequence += 1
        if self._resource_event_queue.full() or not self.is_writer_available:
            self.dropped_event_count += 1
            self._pending_drop_count += 1
            return
        event_values_by_field = {event_field_name: event_field_value for event_field_name, event_field_value in resource_event_attributes.items()
                           if event_field_name in {"resource_id", "execution_id", "parent_resource_id", "borrow_id", "reader_count",
                                                "allocated_bytes", "resource_lease_id", "process_execution_generation",
                                                "memory_deficit_bytes", "requested_growth_bytes", "operation_id", "canvas_id",
                                                "node_id", "resource_kind", "resource_state", "reason", "duration_ms"}
                           and (isinstance(event_field_value, int) or isinstance(event_field_value, str)
                                and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", event_field_value))}
        self._resource_event_queue.put_nowait((self.resource_event_sequence, resource_event_name, event_values_by_field, datetime.now(UTC)))

    def _write_resource_events(self, runtime_log_dir: Path) -> None:
        """Rotate exclusive files and prune closed resource segments under the root lock.

        Args:
            runtime_log_dir: Trusted runtime log location.
        """
        log_segment_index = 0
        resource_log_stream = None
        try:
            while not self._writer_shutdown_event.is_set() or not self._resource_event_queue.empty():
                try:
                    resource_event_sequence, resource_event_name, resource_event_attributes, resource_event_timestamp = self._resource_event_queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                if resource_log_stream is None or resource_log_stream.tell() >= _RESOURCE_LOG_SEGMENT_BYTES:
                    if resource_log_stream:
                        resource_log_stream.close()
                    checked_log_directory = resolve_checked_path(runtime_log_dir)
                    log_segment_suffix = f".{log_segment_index:03d}" if log_segment_index else ""
                    segment_timestamp_text = resource_event_timestamp.strftime("%Y%m%dT%H%M%SZ")
                    active_log_path = checked_log_directory / f"resources-{segment_timestamp_text}-{self.application_runtime_id}{log_segment_suffix}.jsonl"
                    resource_log_stream = active_log_path.open("xb")
                    log_segment_index += 1
                    prune_closed_logs(checked_log_directory, active_log_path, _RESOURCE_LOG_SEGMENT_COUNT - 1, _RESOURCE_LOG_PATTERN)
                resource_log_stream.write((json.dumps({"timestamp":resource_event_timestamp.isoformat(),"event_name":resource_event_name,
                    "attributes":{"runtime_id":self.application_runtime_id,"event_sequence":resource_event_sequence,**resource_event_attributes}},
                    separators=(",",":"))+"\n").encode())
                if self._resource_event_queue.empty():
                    resource_log_stream.flush()
        except (OSError, ValueError, RuntimeError):
            write_fallback_message("stage=resource_events reason=unavailable")
        finally:
            self.is_writer_available = False
            if resource_log_stream:
                resource_log_stream.close()

    def close_event_writer(self) -> None:
        """Stop taking observations and drain the bounded queue."""
        self._writer_shutdown_event.set()
        if self._resource_writer_thread:
            self._resource_writer_thread.join()
