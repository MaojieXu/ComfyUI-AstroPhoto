"""Measure separate write, flush, fsync, sequential read and copy costs."""

from __future__ import annotations

import hashlib
import os
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

from tests.performance.support.scenario import (
    BenchmarkScenarioContext,
    BenchmarkScenarioDefinition,
)

STREAM_CHUNK_BYTES = 1024 * 1024


def _measure_io_span(
    measurement_span_profiler,
    span_metric_name: str,
    *,
    logical_payload_bytes: int | None = None,
):
    """Open one file I/O profiler span with optional logical byte attributes.

    Args:
        measurement_span_profiler: Optional profiler recording the I/O span.
        span_metric_name: Metric name assigned to the measured span.
        logical_payload_bytes: Optional byte count attached as a span attribute.

    Returns:
        A profiler span context manager or a null context when profiling is off.
    """
    if measurement_span_profiler is None:
        return nullcontext()
    span_attribute_values = {
        "stage": "throughput_control",
        "operation": span_metric_name.split(".")[-1],
    }
    if logical_payload_bytes is not None:
        span_attribute_values["logical_bytes"] = logical_payload_bytes
    return measurement_span_profiler.record_profile_span(
        span_metric_name,
        declared_span_category="file",
        declared_span_attributes=span_attribute_values,
    )


def _write_payload_stream(
    target_output_stream,
    source_payload_bytes: bytes,
    measurement_span_profiler,
    *,
    is_sync_required: bool,
    measured_phase_metrics: dict[str, float],
) -> None:
    """Write a payload through a stream with separate write, flush and sync spans.

    Args:
        target_output_stream: Writable binary stream receiving the payload.
        source_payload_bytes: Payload bytes written in fixed-size chunks.
        measurement_span_profiler: Optional profiler recording write, flush and fsync spans.
        is_sync_required: Whether to flush the underlying file descriptor with os.fsync.
        measured_phase_metrics: Mutable metrics receiving write, flush and fsync timings.
    """
    write_start_seconds = time.perf_counter()
    with _measure_io_span(
        measurement_span_profiler,
        "io.write",
        logical_payload_bytes=len(source_payload_bytes),
    ):
        for write_byte_offset in range(0, len(source_payload_bytes), STREAM_CHUNK_BYTES):
            target_output_stream.write(source_payload_bytes[write_byte_offset : write_byte_offset + STREAM_CHUNK_BYTES])
    measured_phase_metrics["write_ms"] = (time.perf_counter() - write_start_seconds) * 1000
    flush_start_seconds = time.perf_counter()
    with _measure_io_span(measurement_span_profiler, "io.flush"):
        target_output_stream.flush()
    measured_phase_metrics["flush_ms"] = (time.perf_counter() - flush_start_seconds) * 1000
    if is_sync_required:
        fsync_start_seconds = time.perf_counter()
        with _measure_io_span(measurement_span_profiler, "io.fsync"):
            os.fsync(target_output_stream.fileno())
        measured_phase_metrics["fsync_ms"] = (time.perf_counter() - fsync_start_seconds) * 1000


def _calculate_file_digest(digest_target_path: Path) -> str:
    """Calculate the SHA-256 hex digest of a file using fixed-size chunks.

    Args:
        digest_target_path: File path whose bytes are hashed.

    Returns:
        Lowercase hexadecimal SHA-256 digest of the full file.
    """
    file_digest_builder = hashlib.sha256()
    with digest_target_path.open("rb") as source_file_stream:
        while streamed_payload_chunk := source_file_stream.read(STREAM_CHUNK_BYTES):
            file_digest_builder.update(streamed_payload_chunk)
    return file_digest_builder.hexdigest()


def run_io_operation_benchmark(
    benchmark_scenario_context: BenchmarkScenarioContext,
) -> None:
    """Run sequential write, read and copy I/O control measurements.

    Args:
        benchmark_scenario_context: Scenario context providing scale, seed and repeat counts.
    """
    payload_size_bytes = int(
        benchmark_scenario_context.scale_parameter_mapping["bytes"]
    )
    benchmark_seed_bytes = benchmark_scenario_context.random_generation_seed.to_bytes(
        8, "little", signed=False
    )
    digest_seed_block = hashlib.sha256(benchmark_seed_bytes).digest()
    source_payload_bytes = (digest_seed_block * ((payload_size_bytes + len(digest_seed_block) - 1) // len(digest_seed_block)))[
        :payload_size_bytes
    ]
    expected_payload_digest = hashlib.sha256(source_payload_bytes).hexdigest()
    benchmark_artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    benchmark_artifact_root.mkdir(parents=True, exist_ok=True)
    io_variant_labels = ("write-nosync", "write-fsync", "read-warm", "copy-fsync")
    if benchmark_scenario_context.execution_mode_name == "trace":
        io_variant_labels = ("write-fsync",)
    for io_variant_label in io_variant_labels:
        for trial_round_index in range(
            benchmark_scenario_context.warmup_trial_count
            + benchmark_scenario_context.formal_trial_count
        ):
            is_warmup_round = (
                trial_round_index < benchmark_scenario_context.warmup_trial_count
            )
            with tempfile.TemporaryDirectory(
                prefix="io-bench-",
                dir=benchmark_artifact_root,
            ) as io_temporary_directory:
                io_root_path = Path(io_temporary_directory)
                source_payload_path = io_root_path / "source.bin"
                if io_variant_label in {"read-warm", "copy-fsync"}:
                    with source_payload_path.open("xb") as source_output_stream:
                        source_output_stream.write(source_payload_bytes)
                        source_output_stream.flush()
                        os.fsync(source_output_stream.fileno())
                target_payload_path = io_root_path / ("copy.bin" if io_variant_label == "copy-fsync" else "target.bin")
                benchmark_measurement_trial = benchmark_scenario_context.create_trial_context(
                    io_variant_label,
                    trial_round_index,
                    is_declared_trial_warmup=is_warmup_round,
                    declared_trial_load={
                        "bytes": payload_size_bytes,
                        "chunk_bytes": STREAM_CHUNK_BYTES,
                        "cache_state": "os-managed",
                    },
                )
                measured_phase_metrics: dict[str, float | str] = {
                    "logical_bytes": payload_size_bytes,
                    "expected_sha256": expected_payload_digest,
                }

                def run_io_round(
                    *,
                    io_variant_label: str = io_variant_label,
                    measured_phase_metrics: dict[str, float | str] = measured_phase_metrics,
                    source_payload_path: Path = source_payload_path,
                    target_payload_path: Path = target_payload_path,
                    benchmark_measurement_trial=benchmark_measurement_trial,
                ):
                    """Run the storage I/O operation selected by the current variant label.

                    Args:
                        io_variant_label: Variant selector for write, read or copy measurement.
                        measured_phase_metrics: Mutable metrics receiving phase timings and digests.
                        source_payload_path: Prepared source path for read and copy variants.
                        target_payload_path: Destination path created by write and copy variants.
                        benchmark_measurement_trial: Trial context providing the optional profiler.

                    Returns:
                        The target path, unused by the read-only variant's validator.
                    """
                    measurement_span_profiler = benchmark_measurement_trial.benchmark_profiler_engine
                    if io_variant_label.startswith("write-"):
                        with target_payload_path.open("xb") as target_output_stream:
                            _write_payload_stream(
                                target_output_stream,
                                source_payload_bytes,
                                measurement_span_profiler,
                                is_sync_required=io_variant_label.endswith("fsync"),
                                measured_phase_metrics=measured_phase_metrics,
                            )
                        return target_payload_path
                    if io_variant_label == "read-warm":
                        read_digest_builder = hashlib.sha256()
                        read_start_seconds = time.perf_counter()
                        read_total_bytes = 0
                        with source_payload_path.open("rb") as source_file_stream:
                            with _measure_io_span(
                                measurement_span_profiler,
                                "io.read",
                                logical_payload_bytes=payload_size_bytes,
                            ):
                                while streamed_payload_chunk := source_file_stream.read(STREAM_CHUNK_BYTES):
                                    read_total_bytes += len(streamed_payload_chunk)
                                    read_digest_builder.update(streamed_payload_chunk)
                        measured_phase_metrics["read_ms"] = (time.perf_counter() - read_start_seconds) * 1000
                        measured_phase_metrics["read_bytes"] = read_total_bytes
                        measured_phase_metrics["observed_sha256"] = read_digest_builder.hexdigest()
                        return target_payload_path
                    copy_digest_builder = hashlib.sha256()
                    measured_phase_metrics["read_bytes"] = 0
                    measured_phase_metrics["write_bytes"] = 0
                    with (
                        source_payload_path.open("rb") as source_copy_stream,
                        target_payload_path.open("xb") as target_copy_stream,
                    ):
                        copy_read_start_seconds = time.perf_counter()
                        with _measure_io_span(
                            measurement_span_profiler,
                            "io.read",
                            logical_payload_bytes=payload_size_bytes,
                        ):
                            while streamed_payload_chunk := source_copy_stream.read(STREAM_CHUNK_BYTES):
                                measured_phase_metrics["read_bytes"] += len(streamed_payload_chunk)
                                copy_digest_builder.update(streamed_payload_chunk)
                                chunk_write_start_seconds = time.perf_counter()
                                with _measure_io_span(
                                    measurement_span_profiler,
                                    "io.write",
                                    logical_payload_bytes=len(streamed_payload_chunk),
                                ):
                                    target_copy_stream.write(streamed_payload_chunk)
                                measured_phase_metrics["write_bytes"] += len(streamed_payload_chunk)
                                measured_phase_metrics["write_ms"] = (
                                    measured_phase_metrics.get("write_ms", 0.0) + (time.perf_counter() - chunk_write_start_seconds) * 1000
                                )
                        measured_phase_metrics["read_ms"] = (time.perf_counter() - copy_read_start_seconds) * 1000
                        copy_flush_start_seconds = time.perf_counter()
                        with _measure_io_span(measurement_span_profiler, "io.flush"):
                            target_copy_stream.flush()
                        measured_phase_metrics["flush_ms"] = (time.perf_counter() - copy_flush_start_seconds) * 1000
                        copy_fsync_start_seconds = time.perf_counter()
                        with _measure_io_span(measurement_span_profiler, "io.fsync"):
                            os.fsync(target_copy_stream.fileno())
                        measured_phase_metrics["fsync_ms"] = (time.perf_counter() - copy_fsync_start_seconds) * 1000
                    measured_phase_metrics["observed_sha256"] = copy_digest_builder.hexdigest()
                    return target_payload_path

                def validate_io_round(
                    output_payload_path: Path,
                    *,
                    io_variant_label: str = io_variant_label,
                    measured_phase_metrics: dict[str, float | str] = measured_phase_metrics,
                ) -> None:
                    """Check the output size, digest and read counter for one I/O round.

                    Args:
                        output_payload_path: Target path inspected for write and copy operations.
                        io_variant_label: Variant selector identifying which checks apply.
                        measured_phase_metrics: Measured phase metrics and digest values for the round.
                    """
                    if io_variant_label in {"write-nosync", "write-fsync", "copy-fsync"}:
                        assert output_payload_path.stat().st_size == payload_size_bytes
                        assert _calculate_file_digest(output_payload_path) == expected_payload_digest
                    if io_variant_label == "read-warm":
                        assert measured_phase_metrics["read_bytes"] == payload_size_bytes
                        assert measured_phase_metrics["observed_sha256"] == expected_payload_digest

                benchmark_measurement_trial.measure_operation_call(
                    run_io_round,
                    validate_record_value_callback=validate_io_round,
                    declared_check_record=f"{io_variant_label}: logical bytes and digest match",
                    collected_metric_records=measured_phase_metrics,
                )


STORAGE_BENCHMARK_SCENARIOS = (
    BenchmarkScenarioDefinition(
        benchmark_scenario_identifier="storage.io_operations",
        scenario_layer_name="storage",
        business_domain_name="file_io",
        scenario_display_title="Sequential file I/O: write, flush, fsync, read and copy",
        scenario_description_text="Same-volume sequential controls separating user-space write/flush/fsync and OS-cache-managed read throughput.",
        scenario_owner_name="tests/performance/storage",
        scenario_entry_file_path="tests/performance/storage/io_operations.py",
        scenario_runner_callback=run_io_operation_benchmark,
        scale_definitions_by_name={
            "smoke": {"bytes": 4 * 1024 * 1024},
            "standard": {"bytes": 32 * 1024 * 1024},
            "large": {"bytes": 256 * 1024 * 1024},
            "stress": {"bytes": 1024 * 1024 * 1024},
        },
        search_tag_names=("v03", "v04", "io", "fsync"),
    ),
)
