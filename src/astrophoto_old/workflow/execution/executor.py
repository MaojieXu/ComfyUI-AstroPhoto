"""Execute declared backends and hand off a complete, immutable set of formal outputs."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING

from ...core.config import write_json_atomically
from ...assets.fits import SUFFIXES
from ...core.errors import FailureEvidence, StorageError, classify_failure
from ...storage.aggregation import omitted_members
from ...storage.manager import fingerprint, source_stat
from ...storage.paths import checked_path, safe_join_workspace
from ..definition import Output
from ..registry import Registration
from ..results import pin_execution
from .batch import FrameFailure, run_batch, verify_image
from .context import ExecutionContext, bind_inputs
from .inputs import result_scope

if TYPE_CHECKING:
    from ...app import AstroPhotoRuntime
    from ...storage.node_results import NodeResults


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    """The native slot values, display receipt and diagnostic-only attributes."""

    values: tuple[object, ...]
    ui: dict[str, list]
    attrs: dict[str, str]


def execute_node(entry: Registration, inputs: dict[str, object], storage: AstroPhotoRuntime,
                 *, node_id: str, metadata: dict | None, checkpoint: Callable[[], None],
                 progress: Callable[[int, int], None] = lambda _done, _total: None) -> ExecutionResult:
    """Execute one instance using only the values delivered by ComfyUI."""
    stage = "resolve_inputs"
    try:
        with ExitStack() as resources:
            software = getattr(storage, "software", None)
            if software is not None:
                resources.enter_context(software.use({entry.bundle_id}))
            run = None
            if any(p.generated for p in entry.node.outputs):
                scope = result_scope(inputs.get("astrophoto_result_scope"), metadata, node_id)
                owner = storage.node_results.for_scope(scope)
                run = resources.enter_context(owner.execution())
            checkpoint()
            attrs: dict[str, str] = {}
            values = bind_inputs(entry, inputs, storage, resources, attrs)
            stage = "prepare_environment"
            env = entry.get_env() if entry.get_env is not None else None
            if entry.get_env is not None and env is None:
                raise StorageError("SOURCE_UNAVAILABLE", f"Environment unavailable for {entry.bundle_id}")
            if entry.node.bind_env:
                env = entry.node.bind_env(storage)
            mode = inputs.get("on_error", entry.node.execution.on_error) if entry.batch else "stop"
            ctx = ExecutionContext(values, {}, env, checkpoint, on_error=mode, progress=progress)
            stage = "prepare_outputs"
            active = [p for p in entry.node.outputs if p.enabled_when is None or p.enabled_when(ctx)]
            generated = [p for p in active if p.generated]
            if generated:
                _allocate(entry, ctx, run, generated)
            stage = "execute_backend"
            checkpoint()
            failures = ()
            if entry.batch:
                if not generated:
                    raise StorageError("INVALID_REQUEST", "Batch has no enabled image destinations")
                failures = run_batch(entry.node, ctx)
                omitted = omitted_members(Path(ctx[entry.node.execution.source]), storage.node_results.root)
                omitted.extend(failure.filename for failure in failures)
                if omitted:
                    write_json_atomically(run / "omitted.json", {"names": omitted})
                returned = None
            else:
                returned = entry.backend(ctx)
                if entry.node.receipt_key:
                    operation, evidence = returned
                    return ExecutionResult((), {entry.node.receipt_key: [operation]}, {**attrs, **evidence})
            stage = "publish_outputs"
            checkpoint()
            results = _returned_values(entry, [p for p in active if not p.generated], returned, run)
            for port, value in results.items():
                if port.type in ("IMAGE_PATH", "FOLDER_PATH"):
                    path = Path(value)
                    if not pin_execution(storage, path) and generated and path.is_relative_to(owner.root / "execution" / "data"):
                        raise StorageError("INVALID_RESPONSE", f"{port.id} cannot retain a superseded result outside a prompt")
            if generated:
                results.update(_publish(entry, ctx, storage, owner, run, failures))
            receipt = _receipt(entry, results, attrs, failures)
            files = []
            for port in generated:
                if entry.port_type(port) == "IMAGE_PATH":
                    path = Path(results[port])
                    files.append(dict(scope=owner.scope, run_id=path.parent.parent.name, port=port.id,
                                      filename=path.name, fingerprint=fingerprint(source_stat(path))))
            if files:
                receipt.ui["astrophoto_execution"] = files
            return receipt
    except Exception as exc:
        failure = exc if isinstance(exc, StorageError) else classify_failure(exc)
        code = failure.code if failure else "INTERNAL_STORAGE_ERROR"
        evidence = failure.diagnostic if failure else None
        if evidence is None:
            reason = {"resolve_inputs": "validate_input", "prepare_outputs": "prepare_outputs_failed",
                      "publish_outputs": "publish_outputs"}.get(stage, "backend_exception")
            evidence = FailureEvidence(stage, reason, {"exception_type": type(exc).__name__})
        raise StorageError(code, f"{entry.node_id} node {node_id} at {stage}: {exc}",
                           diagnostic=evidence, details=failure.details if failure else None) from exc


def _allocate(entry: Registration, ctx: ExecutionContext, run: Path, ports: list[Output]) -> None:
    for port in ports:
        folder = safe_join_workspace(run, port.id)
        folder.mkdir()
        ctx.destinations[port] = folder / "image.fit" if entry.port_type(port) == "IMAGE_PATH" else folder


def _returned_values(entry: Registration, direct: list[Output], returned: object, run: Path | None) -> dict[Output, object]:
    if not direct and returned is None:
        return {}
    if isinstance(returned, Mapping) and returned.keys() == set(direct):
        values = dict(returned)
    elif len(direct) == 1 and not isinstance(returned, Mapping):
        values = {direct[0]: returned}
    else:
        raise StorageError("INVALID_RESPONSE", f"{entry.node_id}: expected values for {[p.id for p in direct]}")
    for port, value in values.items():
        if value is None:
            raise StorageError("OUTPUT_NOT_FOUND", f"{entry.node_id}: missing result for {port.id}")
        if port.type in ("IMAGE_PATH", "FOLDER_PATH"):
            path = checked_path(value)
            if run is not None and path.resolve().is_relative_to(run.parent.resolve()):
                raise StorageError("INVALID_RESPONSE", f"{entry.node_id}: {port.id} references temporary output {path.name}")
            if not (path.is_file() if port.type == "IMAGE_PATH" else path.is_dir()):
                raise StorageError("OUTPUT_NOT_FOUND", f"{entry.node_id}: expected {port.type} for {port.id} at {path}")
            if port.type == "IMAGE_PATH":
                with path.open("rb"):
                    pass
            else:
                next(path.iterdir(), None)
            values[port] = str(path)
        elif port.type in ("String", "Int", "Float", "Boolean"):
            types = {"String": (str,), "Int": (int,), "Float": (float, int), "Boolean": (bool,)}
            if type(value) not in types[port.type]:
                raise StorageError("INVALID_RESPONSE", f"{entry.node_id}: expected {port.type} for {port.id}, got {type(value).__name__}")
            if isinstance(value, float) and not isfinite(value):
                raise StorageError("INVALID_RESPONSE", f"{entry.node_id}: nonfinite output {port.id}: {value}")
    return values


def _publish(entry: Registration, ctx: ExecutionContext, storage: AstroPhotoRuntime, owner: NodeResults,
             run: Path, failures: tuple[FrameFailure, ...]) -> dict[Output, str]:
    if not entry.batch:
        for port, path in ctx.destinations.items():
            ctx.checkpoint()
            if port.type == "IMAGE_PATH":
                verify_image(path)
            else:
                if not checked_path(path).is_dir():
                    raise StorageError("OUTPUT_NOT_FOUND", f"{entry.node_id}: missing folder for {port.id}")
                members = list(path.iterdir())
                if not members:
                    raise StorageError("OUTPUT_NOT_FOUND", f"{entry.node_id}: empty folder for {port.id}")
                for member in members:
                    ctx.checkpoint()
                    if port.members in ("aggregate", "selection"):
                        if not member.is_file():
                            raise StorageError("INVALID_RESPONSE", f"Invalid collected member {member.name}")
                        continue
                    if member.suffix.lower() not in SUFFIXES:
                        raise StorageError("INVALID_RESPONSE", f"{entry.node_id}: unexpected frame {member.name} in {port.id}")
                    verify_image(member)
    if failures:
        write_json_atomically(run / "failures.json", {"status": "partial", "failures": [asdict(failure) for failure in failures]})
    with owner.store.lock:
        target = owner.publish_execution(run, ctx.checkpoint)
        paths = {port: str(target / path.relative_to(run)) for port, path in ctx.destinations.items()}
        # One lease covers every port in the run, including consumers not scheduled yet.
        pin_execution(storage, Path(next(iter(paths.values()))))
    return paths


def _receipt(entry: Registration, results: dict[Output, object], attrs: dict[str, str],
             failures: tuple[FrameFailure, ...]) -> ExecutionResult:
    outputs = entry.node.outputs
    values = tuple(results.get(port) for port in outputs)
    ui = {}
    if any(port.type in ("IMAGE_PATH", "FOLDER_PATH") for port in outputs):
        ui["astrophoto_paths"] = [results.get(port) if port.type in ("IMAGE_PATH", "FOLDER_PATH") else None for port in outputs]
    if entry.node.is_output_node:
        ui["astrophoto_results"] = [{p.id: results[p] for p in outputs if p in results}]
    if entry.batch:
        ui["astrophoto_batch_status"] = ["partial" if failures else "succeeded"]
        ui["astrophoto_batch_failures"] = [asdict(failure) for failure in failures]
    return ExecutionResult(values, ui, attrs)
