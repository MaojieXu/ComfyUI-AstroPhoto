"""Instrument only the synchronous benchmark runner, never a live host."""

from __future__ import annotations

import sys
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from functools import wraps
from time import perf_counter
from typing import Any
from unittest.mock import patch

from astrophoto.core.filesystem.paths import resolve_checked_path
from astrophoto.database.connection import transactions
from astrophoto.database.connection.transactions import DatabaseTransactionManager
from astrophoto.services.media import decoding
from astrophoto.services.media.decoding import fits as fits_image_codec
from astrophoto.services.media.imports import generated, publish, sources, uploads
from astrophoto.storage.media import identity, publication, staging

_ATTRIBUTE_PROBE_METRICS = (
    (decoding, "convert_to_fits", "convert_to_fits"),
    (transactions, "verify_database_identity", "verify_identity"),
    (transactions, "_commit_write_transaction", "_commit"),
    (fits_image_codec, "read_media_pixels", "read_media_pixels"),
    (sources, "_resolve_import_sources", "_resolve_sources"),
    (uploads, "_build_upload_sources", "resolve_upload_sources"),
    (generated, "_set_operation_item", "_set_item"),
    (publish, "_set_operation_item", "_set_item"),
    (publish, "_update_operation_state", "_update_state"),
    (publish, "_update_operation_item", "_update_item"),
    (publication, "add_staged_file", "add_staged_file"),
    (publication, "publish_asset_stage", "publish_asset_stage"),
    (staging, "write_staged_file", "write_stage"),
)
_PAYLOAD_WRITER_PROBES = ((staging, "write_image_payload", "write_image_payload"),)
_TRANSACTION_METHOD_PROBES = (
    ("open_write_transaction", "db_write"),
    ("open_read_session", "db_read"),
)
_REEXPORTED_CALLABLE_PROBES = (
    (identity.read_media_file_identity, "file_identity"),
    (identity.read_regular_file_stat, "regular_file"),
    (identity.read_media_directory_identity, "directory_identity"),
    (resolve_checked_path, "resolve_checked_path"),
)


def assert_import_plan_total(import_preview_plan: Any, expected_plan_total: int) -> None:
    """Assert that a preview plan is allowed and contains the expected item count.

    Args:
        import_preview_plan: Preview plan returned by the import preview service.
        expected_plan_total: Exact number of planned import items required by the benchmark.

    Raises:
        AssertionError: If the plan is blocked or its total differs from the expected count.
    """
    if (
        not import_preview_plan.is_import_allowed
        or import_preview_plan.total_item_count != expected_plan_total
    ):
        raise AssertionError(
            (
                import_preview_plan.import_plan_blocker_messages,
                import_preview_plan.total_item_count,
                expected_plan_total,
            )
        )


class ImportBenchmarkProfile:
    """Record exclusive span timings and byte counts for synchronous import benchmarks."""

    def __init__(self):
        """Initialize empty per-metric counters and thread-local span state."""
        self.span_call_counts = Counter()
        self.span_wall_seconds = Counter()
        self.span_exclusive_seconds = Counter()
        self.payload_byte_counts = Counter()
        self.thread_local_state = threading.local()
        self.metric_update_lock = threading.Lock()

    @contextmanager
    def measure_span_duration(self, span_metric_name: str) -> Iterator[None]:
        """Measure one named span and accumulate inclusive, wall and exclusive time.

        Args:
            span_metric_name: Metric key identifying the measured span.
        """
        span_start_counter = perf_counter()
        thread_span_stack = self.thread_local_state.__dict__.setdefault("stack", [])
        thread_span_stack.append(0.0)
        try:
            yield
        finally:
            elapsed_span_seconds = perf_counter() - span_start_counter
            nested_span_seconds = thread_span_stack.pop()
            with self.metric_update_lock:
                self.span_call_counts[span_metric_name] += 1
                self.span_wall_seconds[span_metric_name] += elapsed_span_seconds
                self.span_exclusive_seconds[span_metric_name] += elapsed_span_seconds - nested_span_seconds
            if thread_span_stack:
                thread_span_stack[-1] += elapsed_span_seconds

    def wrap_callable_metric(
        self,
        probed_target_function: Callable[..., Any],
        probe_metric_name: str,
    ) -> Callable[..., Any]:
        """Wrap a callable so every invocation is recorded under one span metric.

        Args:
            probed_target_function: Original callable retained inside the wrapper.
            probe_metric_name: Metric key recorded around each invocation.

        Returns:
            A wrapper preserving the original callable metadata.
        """

        @wraps(probed_target_function)
        def invoke_wrapped_callable(
            *positional_call_arguments: Any,
            **keyword_call_arguments: Any,
        ) -> Any:
            """Invoke the original callable while recording one measured span.

            Args:
                *positional_call_arguments: Positional arguments forwarded to the original callable.
                **keyword_call_arguments: Keyword arguments forwarded to the original callable.

            Returns:
                The value returned by the original callable.
            """
            with self.measure_span_duration(probe_metric_name):
                return probed_target_function(*positional_call_arguments, **keyword_call_arguments)

        return invoke_wrapped_callable

    def wrap_payload_metric(
        self,
        probed_target_function: Callable[..., Any],
        probe_metric_name: str,
    ) -> Callable[..., Any]:
        """Wrap a payload writer and record the returned payload size in bytes.

        Args:
            probed_target_function: Original payload-writing callable.
            probe_metric_name: Metric key used for both span timing and byte totals.

        Returns:
            A wrapper recording timing and payload byte totals.
        """

        @wraps(probed_target_function)
        def invoke_payload_writer(
            *positional_call_arguments: Any,
            **keyword_call_arguments: Any,
        ) -> Any:
            """Invoke the payload writer and accumulate its returned size in bytes.

            Args:
                *positional_call_arguments: Positional arguments forwarded to the payload writer.
                **keyword_call_arguments: Keyword arguments forwarded to the payload writer.

            Returns:
                The staged payload object returned by the original writer.
            """
            with self.measure_span_duration(probe_metric_name):
                staged_payload_result = probed_target_function(*positional_call_arguments, **keyword_call_arguments)
                with self.metric_update_lock:
                    self.payload_byte_counts[probe_metric_name] += staged_payload_result.media_size_bytes
                return staged_payload_result

        return invoke_payload_writer

    def wrap_transaction_scope(
        self,
        database_transaction_function: Callable[..., Any],
        transaction_metric_name: str,
    ) -> Callable[..., Any]:
        """Wrap a database transaction opener with one measured span metric.

        Args:
            database_transaction_function: Context manager function opening the transaction.
            transaction_metric_name: Metric key recorded around the transaction scope.

        Returns:
            A context manager function measuring the wrapped transaction scope.
        """

        @contextmanager
        def measure_transaction_scope(
            *positional_call_arguments: Any,
            **keyword_call_arguments: Any,
        ) -> Iterator[Any]:
            """Measure one database transaction scope with the configured probe metric.

            Args:
                *positional_call_arguments: Positional arguments forwarded to the transaction opener.
                **keyword_call_arguments: Keyword arguments forwarded to the transaction opener.

            Yields:
                The transaction handle yielded by the wrapped context manager.
            """
            with self.measure_span_duration(transaction_metric_name):
                with database_transaction_function(*positional_call_arguments, **keyword_call_arguments) as opened_transaction_scope:
                    yield opened_transaction_scope

        return measure_transaction_scope

    def _bind_reexported_probe(
        self,
        patch_exit_stack: ExitStack,
        probed_target_function: Callable[..., Any],
        probe_metric_name: str,
    ) -> None:
        """Bind one callable probe to every production module that re-exports it.

        Args:
            patch_exit_stack: Exit stack owning reversible module attribute patches.
            probed_target_function: Original production callable to instrument.
            probe_metric_name: Metric key recorded by the wrapped callable.
        """
        wrapped_probe_callable = self.wrap_callable_metric(probed_target_function, probe_metric_name)
        for candidate_import_module in tuple(sys.modules.values()):
            candidate_module_name = getattr(candidate_import_module, "__name__", "")
            if not isinstance(candidate_module_name, str) or not candidate_module_name.startswith("astrophoto."):
                continue
            reexported_attribute_name = probed_target_function.__name__
            if getattr(candidate_import_module, reexported_attribute_name, None) is probed_target_function:
                patch_exit_stack.enter_context(patch.object(candidate_import_module, reexported_attribute_name, wrapped_probe_callable))

    @contextmanager
    def activate_import_probes(self) -> Iterator[None]:
        """Activate all synchronous import probes for the duration of the context."""
        with ExitStack() as probe_exit_stack:
            for probe_owner_scope, target_attribute_name, probe_metric_name in _ATTRIBUTE_PROBE_METRICS:
                original_probe_callable = getattr(probe_owner_scope, target_attribute_name)
                wrapped_probe_callable = self.wrap_callable_metric(original_probe_callable, probe_metric_name)
                probe_exit_stack.enter_context(patch.object(probe_owner_scope, target_attribute_name, wrapped_probe_callable))
            for probe_owner_scope, target_attribute_name, probe_metric_name in _PAYLOAD_WRITER_PROBES:
                original_probe_callable = getattr(probe_owner_scope, target_attribute_name)
                wrapped_payload_callable = self.wrap_payload_metric(original_probe_callable, probe_metric_name)
                probe_exit_stack.enter_context(patch.object(probe_owner_scope, target_attribute_name, wrapped_payload_callable))
            for transaction_method_name, transaction_metric_name in _TRANSACTION_METHOD_PROBES:
                original_transaction_method = getattr(DatabaseTransactionManager, transaction_method_name)
                measured_transaction_scope = self.wrap_transaction_scope(original_transaction_method, transaction_metric_name)
                probe_exit_stack.enter_context(
                    patch.object(DatabaseTransactionManager, transaction_method_name, measured_transaction_scope)
                )
            for probed_target_function, probe_metric_name in _REEXPORTED_CALLABLE_PROBES:
                self._bind_reexported_probe(probe_exit_stack, probed_target_function, probe_metric_name)
            yield

    def build_profile_record(self) -> dict[str, dict[str, float | int]]:
        """Return the recorded call, timing and payload byte counters."""
        return {
            "calls": dict(self.span_call_counts),
            "seconds": dict(self.span_wall_seconds),
            "exclusive": dict(self.span_exclusive_seconds),
            "bytes": dict(self.payload_byte_counts),
        }
