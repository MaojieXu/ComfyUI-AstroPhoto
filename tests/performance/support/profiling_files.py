"""File operation categories, primitive wrappers and M04 summaries."""

from __future__ import annotations

import builtins
import io
import os
from collections import defaultdict
from contextlib import ExitStack
from typing import Any

PRIMITIVE_OPERATIONS = {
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


def install_file_primitives(profiler: Any, stack: ExitStack) -> None:
    for attribute, operation in PRIMITIVE_OPERATIONS.items():
        profiler.patch_attribute(
            stack,
            os,
            attribute,
            f"file.os.{attribute}",
            category="file",
            static_attributes={"io_primitive": True, "operation": operation},
        )
    profiler.patch_attribute(
        stack,
        io,
        "open",
        "file.io.open",
        category="file",
        static_attributes={"io_primitive": True, "operation": "open"},
    )
    profiler.patch_attribute(
        stack,
        builtins,
        "open",
        "file.builtins.open",
        category="file",
        static_attributes={"io_primitive": True, "operation": "open"},
    )


def _stage_for(span: Any) -> str:
    stage = span.attributes.get("stage")
    if isinstance(stage, str) and stage:
        return stage
    if span.name.startswith(("file.os.", "file.io.", "file.builtins.")):
        return "unspecified_primitive"
    if span.name.startswith(("file.file_identity", "file.regular_file", "file.directory_identity", "file.checked_path")):
        return "metadata"
    if span.name.startswith(("file.rename", "file.move", "file.publish")):
        return "final"
    if span.name.startswith(("file.write_", "file.stage_")):
        return "staging"
    return "unspecified"


def file_operations_summary(spans: list[Any]) -> dict[str, Any]:
    stages: dict[str, dict[str, Any]] = defaultdict(lambda: {"boundaries": {}, "primitives": {}, "logical_bytes_by_boundary": {}})
    operations: dict[str, dict[str, Any]] = {}
    for span in spans:
        if span.category != "file":
            continue
        stage = _stage_for(span)
        measurement = "primitive" if span.attributes.get("io_primitive") else "boundary"
        collection = "primitives" if measurement == "primitive" else "boundaries"
        operation = str(span.attributes.get("operation") or span.name.split("file.", 1)[-1])
        bucket = stages[stage][collection].setdefault(
            operation,
            {"calls": 0, "errors": 0, "total_ms": 0.0, "max_ms": 0.0, "logical_bytes": 0},
        )
        duration = span.duration_ns / 1_000_000
        bucket["calls"] += 1
        bucket["errors"] += int(span.error is not None)
        bucket["total_ms"] += duration
        bucket["max_ms"] = max(bucket["max_ms"], duration)
        logical = span.attributes.get("logical_bytes")
        if isinstance(logical, (int, float)):
            bucket["logical_bytes"] += int(logical)
            if measurement == "boundary":
                stages[stage]["logical_bytes_by_boundary"][operation] = stages[stage]["logical_bytes_by_boundary"].get(operation, 0) + int(
                    logical
                )
        aggregate = operations.setdefault(
            span.name,
            {
                "stage": stage,
                "measurement": measurement,
                "calls": 0,
                "errors": 0,
                "total_ms": 0.0,
                "max_ms": 0.0,
                "logical_bytes": 0,
            },
        )
        aggregate["calls"] += 1
        aggregate["errors"] += int(span.error is not None)
        aggregate["total_ms"] += duration
        aggregate["max_ms"] = max(aggregate["max_ms"], duration)
        if isinstance(logical, (int, float)):
            aggregate["logical_bytes"] += int(logical)
    for stage in stages.values():
        for collection in ("boundaries", "primitives"):
            for values in stage[collection].values():
                values["total_ms"] = round(values["total_ms"], 6)
                values["max_ms"] = round(values["max_ms"], 6)
        if stage["logical_bytes_by_boundary"]:
            stage["example_bytes"] = max(stage["logical_bytes_by_boundary"].values())
        del stage["logical_bytes_by_boundary"]
    for values in operations.values():
        values["total_ms"] = round(values["total_ms"], 6)
        values["max_ms"] = round(values["max_ms"], 6)
    return {"stages": dict(sorted(stages.items())), "operations": dict(sorted(operations.items()))}
