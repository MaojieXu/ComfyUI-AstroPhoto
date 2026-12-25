"""File operation categories, primitive wrappers and M04 summaries."""

from __future__ import annotations

import builtins
import io
import os
from collections import defaultdict
from contextlib import ExitStack
from typing import Any

PRIMITIVE_FILE_OPERATION_CATALOG = {
    "stat": "stat",
    "lstat": "lstat",
    "fstat": "fstat",
    "mkdir": "mkdir",
    "rename": "rename",
    "replace": "replace",
    "unlink": "unlink",
    "scandir": "list_directory",
    "listdir": "list_directory",
    "fsync": "fsync",
}


def install_file_operation_probes(
    active_benchmark_profiler: Any,
    exit_stack_manager: ExitStack,
) -> None:
    """Install profiler probes around Python and filesystem primitives.

    Args:
        active_benchmark_profiler: Active profiler receiving span observations.
        exit_stack_manager: Exit stack that restores patched callables.
    """
    for (
        patched_attribute_name,
        primitive_operation_name,
    ) in PRIMITIVE_FILE_OPERATION_CATALOG.items():
        active_benchmark_profiler.install_attribute_patch(
            exit_stack_manager,
            os,
            patched_attribute_name,
            f"file.os.{patched_attribute_name}",
            patch_attribute_category="file",
            patch_attribute_static_attributes={
                "io_primitive": True,
                "operation": primitive_operation_name,
            },
        )
    active_benchmark_profiler.install_attribute_patch(
        exit_stack_manager,
        io,
        "open",
        "file.io.open",
        patch_attribute_category="file",
        patch_attribute_static_attributes={"io_primitive": True, "operation": "open"},
    )
    active_benchmark_profiler.install_attribute_patch(
        exit_stack_manager,
        builtins,
        "open",
        "file.builtins.open",
        patch_attribute_category="file",
        patch_attribute_static_attributes={"io_primitive": True, "operation": "open"},
    )


def _resolve_file_operation_stage(recorded_profile_span: Any) -> str:
    """Resolve the file-workflow stage represented by one profile span.

    Args:
        recorded_profile_span: Recorded span whose attributes and name are classified.
    """
    resolved_operation_stage = recorded_profile_span.span_attribute_mapping.get("stage")
    if isinstance(resolved_operation_stage, str) and resolved_operation_stage:
        return resolved_operation_stage
    if recorded_profile_span.declared_span_name.startswith(
        ("file.os.", "file.io.", "file.builtins.")
    ):
        return "unspecified_primitive"
    if recorded_profile_span.declared_span_name.startswith(
        (
            "file.file_identity",
            "file.regular_file",
            "file.directory_identity",
            "file.checked_path",
        )
    ):
        return "metadata"
    if recorded_profile_span.declared_span_name.startswith(
        ("file.rename", "file.move", "file.publish")
    ):
        return "final"
    if recorded_profile_span.declared_span_name.startswith(("file.write_", "file.stage_")):
        return "staging"
    return "unspecified"


def build_file_operation_summary(
    recorded_file_spans: list[Any],
) -> dict[str, Any]:
    """Aggregate recorded file spans by workflow stage and operation.

    Args:
        recorded_file_spans: File-category profile spans to aggregate.
    """
    file_stage_metrics_by_stage_name: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "boundaries": {},
            "primitives": {},
            "logical_bytes_by_boundary": {},
        }
    )
    file_operation_metrics_by_span_name: dict[str, dict[str, Any]] = {}
    for recorded_file_span in recorded_file_spans:
        if recorded_file_span.span_category_name != "file":
            continue
        resolved_file_stage = _resolve_file_operation_stage(
            recorded_file_span
        )
        recording_measurement_kind = (
            "primitive"
            if recorded_file_span.span_attribute_mapping.get("io_primitive")
            else "boundary"
        )
        collection_bucket_name = (
            "primitives"
            if recording_measurement_kind == "primitive"
            else "boundaries"
        )
        primitive_operation_name = str(
            recorded_file_span.span_attribute_mapping.get("operation")
            or recorded_file_span.declared_span_name.split("file.", 1)[-1]
        )
        operation_metric_bucket = file_stage_metrics_by_stage_name[
            resolved_file_stage
        ][
            collection_bucket_name
        ].setdefault(
            primitive_operation_name,
            {
                "calls": 0,
                "errors": 0,
                "total_ms": 0.0,
                "max_ms": 0.0,
                "logical_bytes": 0,
            },
        )
        computed_duration_ms = recorded_file_span.span_duration_ns / 1_000_000
        operation_metric_bucket["calls"] += 1
        operation_metric_bucket["errors"] += int(
            recorded_file_span.failure_message_text is not None
        )
        operation_metric_bucket["total_ms"] += computed_duration_ms
        operation_metric_bucket["max_ms"] = max(
            operation_metric_bucket["max_ms"],
            computed_duration_ms,
        )
        logical_file_bytes = recorded_file_span.span_attribute_mapping.get("logical_bytes")
        if isinstance(logical_file_bytes, (int, float)):
            operation_metric_bucket["logical_bytes"] += int(logical_file_bytes)
            if recording_measurement_kind == "boundary":
                file_stage_metrics_by_stage_name[resolved_file_stage][
                    "logical_bytes_by_boundary"
                ][primitive_operation_name] = (
                    file_stage_metrics_by_stage_name[resolved_file_stage][
                        "logical_bytes_by_boundary"
                    ].get(primitive_operation_name, 0)
                    + int(logical_file_bytes)
                )
        aggregate_operation_metrics = file_operation_metrics_by_span_name.setdefault(
            recorded_file_span.declared_span_name,
            {
                "stage": resolved_file_stage,
                "measurement": recording_measurement_kind,
                "calls": 0,
                "errors": 0,
                "total_ms": 0.0,
                "max_ms": 0.0,
                "logical_bytes": 0,
            },
        )
        aggregate_operation_metrics["calls"] += 1
        aggregate_operation_metrics["errors"] += int(
            recorded_file_span.failure_message_text is not None
        )
        aggregate_operation_metrics["total_ms"] += computed_duration_ms
        aggregate_operation_metrics["max_ms"] = max(
            aggregate_operation_metrics["max_ms"],
            computed_duration_ms,
        )
        if isinstance(logical_file_bytes, (int, float)):
            aggregate_operation_metrics["logical_bytes"] += int(
                logical_file_bytes
            )
    for stage_summary_record in file_stage_metrics_by_stage_name.values():
        for collection_bucket_name in ("boundaries", "primitives"):
            for operation_metric_values in stage_summary_record[
                collection_bucket_name
            ].values():
                operation_metric_values["total_ms"] = round(
                    operation_metric_values["total_ms"],
                    6,
                )
                operation_metric_values["max_ms"] = round(
                    operation_metric_values["max_ms"],
                    6,
                )
        if stage_summary_record["logical_bytes_by_boundary"]:
            stage_summary_record["example_bytes"] = max(
                stage_summary_record["logical_bytes_by_boundary"].values()
            )
        del stage_summary_record["logical_bytes_by_boundary"]
    for operation_metric_values in file_operation_metrics_by_span_name.values():
        operation_metric_values["total_ms"] = round(
            operation_metric_values["total_ms"],
            6,
        )
        operation_metric_values["max_ms"] = round(
            operation_metric_values["max_ms"],
            6,
        )
    return {
        "stages": dict(sorted(file_stage_metrics_by_stage_name.items())),
        "operations": dict(sorted(file_operation_metrics_by_span_name.items())),
    }
