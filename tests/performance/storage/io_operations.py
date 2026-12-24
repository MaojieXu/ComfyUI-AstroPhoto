"""Measure separate write, flush, fsync, sequential read and copy costs."""

from __future__ import annotations

import hashlib
import os
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

from tests.performance.support.scenario import Scenario, ScenarioContext

CHUNK_SIZE = 1024 * 1024


def _span(profiler, name: str, *, logical_bytes: int | None = None):
    if profiler is None:
        return nullcontext()
    attributes = {"stage": "throughput_control", "operation": name.split(".")[-1]}
    if logical_bytes is not None:
        attributes["logical_bytes"] = logical_bytes
    return profiler.span(name, category="file", attributes=attributes)


def _write_all(stream, payload: bytes, profiler, *, sync: bool, phases: dict[str, float]) -> None:
    write_start = time.perf_counter()
    with _span(profiler, "io.write", logical_bytes=len(payload)):
        for offset in range(0, len(payload), CHUNK_SIZE):
            stream.write(payload[offset : offset + CHUNK_SIZE])
    phases["write_ms"] = (time.perf_counter() - write_start) * 1000
    flush_start = time.perf_counter()
    with _span(profiler, "io.flush"):
        stream.flush()
    phases["flush_ms"] = (time.perf_counter() - flush_start) * 1000
    if sync:
        fsync_start = time.perf_counter()
        with _span(profiler, "io.fsync"):
            os.fsync(stream.fileno())
        phases["fsync_ms"] = (time.perf_counter() - fsync_start) * 1000


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def run(context: ScenarioContext) -> None:
    size = int(context.scale_parameters["bytes"])
    seed = context.seed.to_bytes(8, "little", signed=False)
    block = hashlib.sha256(seed).digest()
    payload = (block * ((size + len(block) - 1) // len(block)))[:size]
    expected_digest = hashlib.sha256(payload).hexdigest()
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    variants = ("write-nosync", "write-fsync", "read-warm", "copy-fsync")
    if context.mode == "trace":
        variants = ("write-fsync",)
    for label in variants:
        for index in range(context.warmup + context.runs):
            warmup = index < context.warmup
            with tempfile.TemporaryDirectory(prefix="io-bench-", dir=artifact_root) as temporary:
                root = Path(temporary)
                source = root / "source.bin"
                if label in {"read-warm", "copy-fsync"}:
                    with source.open("xb") as stream:
                        stream.write(payload)
                        stream.flush()
                        os.fsync(stream.fileno())
                target = root / ("copy.bin" if label == "copy-fsync" else "target.bin")
                trial = context.trial(
                    label,
                    index,
                    warmup=warmup,
                    load={
                        "bytes": size,
                        "chunk_bytes": CHUNK_SIZE,
                        "cache_state": "os-managed",
                    },
                )
                phases: dict[str, float] = {"logical_bytes": size, "expected_sha256": expected_digest}

                def operation(*, label=label, phases=phases, source=source, target=target, trial=trial):
                    """Run the storage I/O operation with the current case's inputs."""
                    profiler = trial.profiler
                    if label.startswith("write-"):
                        with target.open("xb") as stream:
                            _write_all(stream, payload, profiler, sync=label.endswith("fsync"), phases=phases)
                        return target
                    if label == "read-warm":
                        digest = hashlib.sha256()
                        started = time.perf_counter()
                        read_bytes = 0
                        with source.open("rb") as stream:
                            with _span(profiler, "io.read", logical_bytes=size):
                                while chunk := stream.read(CHUNK_SIZE):
                                    read_bytes += len(chunk)
                                    digest.update(chunk)
                        phases["read_ms"] = (time.perf_counter() - started) * 1000
                        phases["read_bytes"] = read_bytes
                        phases["observed_sha256"] = digest.hexdigest()
                        return target
                    digest = hashlib.sha256()
                    phases["read_bytes"] = 0
                    phases["write_bytes"] = 0
                    with source.open("rb") as src, target.open("xb") as dst:
                        read_started = time.perf_counter()
                        with _span(profiler, "io.read", logical_bytes=size):
                            while chunk := src.read(CHUNK_SIZE):
                                phases["read_bytes"] += len(chunk)
                                digest.update(chunk)
                                write_started = time.perf_counter()
                                with _span(profiler, "io.write", logical_bytes=len(chunk)):
                                    dst.write(chunk)
                                phases["write_bytes"] += len(chunk)
                                phases["write_ms"] = phases.get("write_ms", 0.0) + (time.perf_counter() - write_started) * 1000
                        phases["read_ms"] = (time.perf_counter() - read_started) * 1000
                        flush_started = time.perf_counter()
                        with _span(profiler, "io.flush"):
                            dst.flush()
                        phases["flush_ms"] = (time.perf_counter() - flush_started) * 1000
                        sync_started = time.perf_counter()
                        with _span(profiler, "io.fsync"):
                            os.fsync(dst.fileno())
                        phases["fsync_ms"] = (time.perf_counter() - sync_started) * 1000
                    phases["observed_sha256"] = digest.hexdigest()
                    return target

                def validate(path: Path, *, label=label, phases=phases) -> None:
                    """Check the expected storage I/O outcome for this iteration."""
                    if label in {"write-nosync", "write-fsync", "copy-fsync"}:
                        assert path.stat().st_size == size
                        assert _digest(path) == expected_digest
                    if label == "read-warm":
                        assert phases["read_bytes"] == size
                        assert phases["observed_sha256"] == expected_digest

                trial.measure(
                    operation,
                    validate=validate,
                    check=f"{label}: logical bytes and digest match",
                    metrics=phases,
                )


SCENARIOS = (
    Scenario(
        id="storage.io_operations",
        layer="storage",
        business="file_io",
        title="Sequential file I/O: write, flush, fsync, read and copy",
        description="Same-volume sequential controls separating user-space write/flush/fsync and OS-cache-managed read throughput.",
        owner="tests/performance/storage",
        entry="tests/performance/storage/io_operations.py",
        runner=run,
        scales={
            "smoke": {"bytes": 4 * 1024 * 1024},
            "standard": {"bytes": 32 * 1024 * 1024},
            "large": {"bytes": 256 * 1024 * 1024},
            "stress": {"bytes": 1024 * 1024 * 1024},
        },
        tags=("v03", "v04", "io", "fsync"),
    ),
)
