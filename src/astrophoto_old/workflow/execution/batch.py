"""Apply one batch strategy and publish only frames with all required outputs."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from ...assets.fits import SUFFIXES, inspect_fits
from ...core.errors import StorageError
from ...storage.paths import checked_path
from ..definition import Input, NodeDefinition, Output
from .context import ExecutionContext


@dataclass(frozen=True, slots=True)
class FrameFailure:
    """An identifiable frame failure, distinct from failure of the entire task."""

    filename: str
    stage: str
    reason: str


def frame_failure(error: StorageError, filename: str, stage: str, on_error: str, *, context: str = "") -> FrameFailure:
    """Only skip isolated frame failures, including missing files during output verification."""
    if error.code not in {"FITS_INVALID", "SOURCE_UNREADABLE"} and not (
        stage == "verify_output" and error.code == "OUTPUT_NOT_FOUND"
    ):
        raise error
    if on_error != "skip":
        if context:
            raise StorageError(error.code, f"{context}: {error}") from error
        raise error
    return FrameFailure(filename, stage, str(error))


def require_uniform_dimensions(node_id: str, frames: Iterable[tuple[str, tuple[int, int]]]) -> None:
    """Require the same full-resolution input grid before processing a complete batch."""
    expected = None
    for name, size in frames:
        if expected is not None and size != expected:
            raise StorageError("INVALID_REQUEST", f"{node_id}: batch dimensions for {name}: "
                               f"{size[0]}x{size[1]}, expected {expected[0]}x{expected[1]}")
        expected = size


def run_batch(node: NodeDefinition, ctx: ExecutionContext) -> tuple[FrameFailure, ...]:
    """Prefer an equivalent native operation; never retry a failed native call."""
    policy = node.execution
    on_error = ctx.on_error
    if policy is None or on_error not in policy.error_modes:
        raise StorageError("INVALID_REQUEST", f"{node.node_id}: invalid batch mode {on_error!r}")
    folder = Path(ctx[policy.source])
    frames = sorted(checked_path(p) for p in folder.iterdir() if p.suffix.lower() in SUFFIXES and p.is_file())
    if not frames:
        raise StorageError("SOURCE_NOT_FOUND", f"{node.node_id}: no FITS frames in {folder}")
    ctx.checkpoint()
    if policy.require_same_size:
        def dimensions():
            for frame in frames:
                ctx.checkpoint()
                info, _ = inspect_fits(frame)
                yield frame.name, (info.width, info.height)

        require_uniform_dimensions(node.node_id, dimensions())
    native = policy.native is not None and (policy.supports_native is None or policy.supports_native(ctx))
    # Never infer successful frames solely from a directory left by a failed call.
    if native:
        failures = policy.native(ctx)
    else:
        failures = _each_frame(node, ctx, policy.source, frames, on_error)
    ctx.checkpoint()
    if failures is None:
        failures = ()
    if not isinstance(failures, (tuple, list)) or not all(isinstance(f, FrameFailure) for f in failures):
        raise StorageError("INVALID_RESPONSE", f"{node.node_id}: native batch did not identify its failed frames")
    expected = {frame.name for frame in frames}
    failed = {failure.filename for failure in failures}
    if not failed <= expected or len(failed) != len(failures):
        raise StorageError("INVALID_RESPONSE", f"{node.node_id}: inconsistent native batch failure list")
    if failed and (on_error == "stop" or failed == expected):
        raise StorageError("OUTPUT_NOT_FOUND", f"{node.node_id}: {len(failed)}/{len(frames)} frames failed: {failures[0]}")
    expected -= failed
    for port, directory in ctx.destinations.items():
        paths = {p.name: p for p in checked_path(directory).iterdir()}
        if paths.keys() != expected:
            raise StorageError("OUTPUT_NOT_FOUND", f"{node.node_id}: batch port {port.id} has {len(paths)} entries, "
                               f"expected {len(expected)} matching successful input frames")
        if native:
            for path in paths.values():
                ctx.checkpoint()
                verify_image(path)
    return tuple(failures)


def verify_image(path: Path) -> None:
    """Require a readable FITS output owned by this run, not a link to an input."""
    if not checked_path(path).is_file() or path.stat().st_nlink != 1:
        raise StorageError("OUTPUT_NOT_FOUND", f"Expected a new FITS file at {path}")
    inspect_fits(path)


def _each_frame(node: NodeDefinition, ctx: ExecutionContext, source: Input,
                frames: list[Path], on_error: str) -> tuple[FrameFailure, ...]:
    failures = []
    for index, frame in enumerate(frames):
        ctx.checkpoint()
        targets: dict[Output, Path] = {port: folder / frame.name for port, folder in ctx.destinations.items()}
        current = replace(ctx, values={**ctx.values, source: str(frame)}, destinations=targets)
        stage = "backend"
        try:
            if node.backend(current) is not None:
                raise StorageError("INVALID_RESPONSE", f"{node.node_id}: a frame transform must write its declared outputs")
            ctx.checkpoint()
            stage = "verify_output"
            for path in targets.values():
                verify_image(path)
        except StorageError as exc:
            ctx.checkpoint()
            failure = frame_failure(exc, frame.name, stage, on_error,
                                    context=f"{node.node_id}: {stage} failed for {frame.name} after {index} completed frames")
            for path in targets.values():
                checked_path(path).unlink(missing_ok=True)
            failures.append(failure)
    return tuple(failures)
