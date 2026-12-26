"""Exclusive wall time and sampled RSS for the single-threaded Asset coordinator."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import ExitStack, contextmanager
from threading import Event, Thread
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import psutil

from astrophoto.services.media.decoding import video
from astrophoto.services.media.imports import prepare as import_preparation_module
from astrophoto.storage.media import reading, staging

from .import_profile import ImportBenchmarkProfile


class VideoImportProfile(ImportBenchmarkProfile):
    """Sample exclusive wall time, RSS peaks and phase timings for one SER import."""

    def __init__(self):
        """Initialize video-specific sampling counters and process state."""
        super().__init__()
        self.profiled_span_names = []
        self.peak_rss_bytes_by_phase = Counter()
        self.sampled_phase_counts = Counter()
        self.profiled_process_handle = psutil.Process()
        self.process_rss_baseline_bytes = self.profiled_process_handle.memory_info().rss

    @contextmanager
    def measure_span_duration(self, span_metric_name: str) -> Iterator[None]:
        """Track the active span name stack around the parent span timer.

        Args:
            span_metric_name: Metric key identifying the measured span.
        """
        self.profiled_span_names.append(span_metric_name)
        try:
            with super().measure_span_duration(span_metric_name):
                yield
        finally:
            self.profiled_span_names.pop()

    def measure_iterated_items(
        self,
        iterated_source_items: Iterable[Any],
        probe_metric_name: str,
    ) -> Iterator[Any]:
        """Yield items while recording one span for each iterator advance.

        Args:
            iterated_source_items: Source items consumed lazily.
            probe_metric_name: Metric key recorded around each item advance.

        Yields:
            Each item produced by the source iterator.
        """
        source_item_iterator = iter(iterated_source_items)
        while True:
            with self.measure_span_duration(probe_metric_name):
                iterated_source_item = next(source_item_iterator, None)
            if iterated_source_item is None:
                return
            yield iterated_source_item
            del iterated_source_item

    @contextmanager
    def activate_import_probes(self) -> Iterator[None]:
        """Activate import, video decoding and staging probes for one benchmark pass."""
        original_video_frame_decoder = video._decode_video_frames
        original_ser_frame_reader = video.stream_ser_frame_views
        original_source_open_function = reading.open_verified_source

        def measure_video_frames(source_video_container: Any, *positional_frame_arguments: Any) -> Iterator[Any]:
            """Wrap the video frame iterator with per-frame format timing.

            Args:
                source_video_container: Container passed to the original frame iterator.
                *positional_frame_arguments: Additional arguments forwarded to the frame iterator.

            Returns:
                An iterator yielding frames with measured format conversion spans.
            """

            def decode_video_track(encoded_video_track: Any) -> Iterator[Any]:
                """Time individual frames from the original PyAV decoder.

                Args:
                    encoded_video_track: Track requested by the production iterator.
                """
                return self.measure_iterated_items(source_video_container.decode(encoded_video_track), "decode")

            return self.measure_iterated_items(
                original_video_frame_decoder(
                    SimpleNamespace(decode=decode_video_track),
                    *positional_frame_arguments,
                ),
                "frame_format",
            )

        def measure_ser_frames(*source_ser_arguments: Any) -> Iterator[Any]:
            """Wrap the SER frame iterator with per-frame read timing.

            Args:
                *source_ser_arguments: Positional arguments forwarded to the SER iterator.

            Returns:
                An iterator yielding SER frames with measured read spans.
            """
            return self.measure_iterated_items(
                original_ser_frame_reader(*source_ser_arguments),
                "ser_read",
            )

        @contextmanager
        def measure_source_context(
            *positional_open_arguments: Any,
            **keyword_open_arguments: Any,
        ) -> Iterator[Any]:
            """Measure the source context manager and its active read scope.

            Args:
                *positional_open_arguments: Positional arguments forwarded to the source opener.
                **keyword_open_arguments: Keyword arguments forwarded to the source opener.

            Yields:
                The opened source object while the source span is active.
            """
            with original_source_open_function(*positional_open_arguments, **keyword_open_arguments) as opened_source_handle:
                with self.measure_span_duration("source"):
                    yield opened_source_handle

        with ExitStack() as patch_exit_stack:
            patch_exit_stack.enter_context(super().activate_import_probes())
            for probe_owner_scope, target_attribute_name, probe_metric_name in (
                (import_preparation_module, "convert_to_ser", "convert"),
                (staging._StageBudgetWriter, "write", "write"),
                (video, "write_ser_stream", "ser_writer"),
            ):
                original_probe_callable = getattr(probe_owner_scope, target_attribute_name)
                wrapped_probe_callable = self.wrap_callable_metric(original_probe_callable, probe_metric_name)
                patch_exit_stack.enter_context(patch.object(probe_owner_scope, target_attribute_name, wrapped_probe_callable))
            patch_exit_stack.enter_context(patch.object(video, "_decode_video_frames", measure_video_frames))
            patch_exit_stack.enter_context(patch.object(video, "stream_ser_frame_views", measure_ser_frames))
            patch_exit_stack.enter_context(patch.object(reading, "open_verified_source", measure_source_context))
            yield

    @contextmanager
    def record_process_memory_samples(self) -> Iterator[None]:
        """Sample process RSS in a background thread while the measured scope runs."""
        sampler_stop_event = Event()

        def record_memory_observation() -> None:
            """Record peak RSS and sample counts for the currently active span phase."""
            while not sampler_stop_event.wait(0.002):
                active_span_name = self.profiled_span_names[-1] if self.profiled_span_names else "between"
                current_rss_bytes = self.profiled_process_handle.memory_info().rss
                self.peak_rss_bytes_by_phase[active_span_name] = max(
                    current_rss_bytes,
                    self.peak_rss_bytes_by_phase[active_span_name],
                )
                self.sampled_phase_counts[active_span_name] += 1

        memory_sampler_thread = Thread(target=record_memory_observation, daemon=True)
        self.process_rss_baseline_bytes = self.profiled_process_handle.memory_info().rss
        memory_sampler_thread.start()
        try:
            yield
        finally:
            sampler_stop_event.set()
            memory_sampler_thread.join()

    def collect_profile_metrics(self) -> dict[str, object]:
        """Return timing, byte and sampled RSS metrics using the report field names.

        Returns:
            Mapping of measured counters, timing values and sampled RSS peaks.
        """
        return {
            **self.build_profile_record(),
            "rss": dict(self.peak_rss_bytes_by_phase),
            "samples": dict(self.sampled_phase_counts),
            "rss_start": self.process_rss_baseline_bytes,
            "peak": max(self.peak_rss_bytes_by_phase.values(), default=self.process_rss_baseline_bytes),
        }
