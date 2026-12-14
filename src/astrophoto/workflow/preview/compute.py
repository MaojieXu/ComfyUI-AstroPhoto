"""Resolve a preview target to a minimal graph of independent frame calculations."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

from ...assets.fits import SUFFIXES, inspect_fits, preview_dimensions
from ...core.errors import StorageError
from ...storage.manager import fingerprint, source_stat
from ...storage.node_results import tab_node_scope
from ...storage.paths import checked_path, safe_join_workspace
from ..definition import validate_parameter_value
from ..execution.batch import FrameFailure, frame_failure, require_uniform_dimensions, verify_image
from ..execution.context import ExecutionContext, bind_inputs
from ..execution.inputs import resolve_file, resolve_folder
from ..registry import Registration
from .frames import display_divisor, linear_pixels


def _immutable(value):
    if isinstance(value, (list, tuple)):
        return tuple(_immutable(item) for item in value)
    return value


@dataclass(frozen=True)
class Link:
    """Reference a declared output by instance and port."""
    node: str
    port: str


@dataclass(frozen=True)
class Node:
    """Snapshot a registered type with its parameters and wired inputs."""
    type: str
    inputs: dict[str, object]


@dataclass(eq=False)
class Call:
    """Identify one invocation shared by every output port."""
    scope: str
    frame: str
    name: str
    entry: Registration | None
    params: dict
    inputs: dict
    sources: dict
    group: tuple
    key: tuple
    source: Path | None = None
    on_error: str = "stop"


class SkippedFrame(StorageError):
    """Pass one attributable failure through a frame chain to its directory consumer."""

    def __init__(self, error: StorageError, failure: FrameFailure):
        super().__init__(error.code, f"{failure.filename} at {failure.stage}: {failure.reason}")
        self.failure = failure


def revision(path):
    """Include file replacement in the identity even when the path is unchanged."""
    return tuple(fingerprint(source_stat(path)))


class Planner:
    """Resolve metadata lazily within one immutable canvas snapshot."""

    def __init__(self, storage, registry, tab, graph, binning):
        self.storage, self.registry, self.tab = storage, registry, tab
        self.graph, self.binning = graph, binning
        self.memo = {}
        self.visiting = set()

    def frames(self, node_id, port, direction="output"):
        """List candidates without loading pixels or submitting a prompt."""
        key = node_id, direction, port
        if key in self.memo:
            return self.memo[key]
        if node_id in self.visiting:
            raise StorageError("INVALID_REQUEST", f"Preview cycle at {node_id}/{port}")
        self.visiting.add(node_id)
        try:
            node = self.graph.get(node_id)
            entry = self.registry.get(node.type) if node else None
            if not entry:
                raise StorageError("PREVIEW_UNAVAILABLE", f"No preview registration for node {node_id}")
            scope = tab_node_scope(self.tab, node_id)
            fields = entry.node.inputs + entry.node.extra_inputs
            if direction == "input":
                field = next((p for p in fields if p.id == port and p.preview), None)
                if not field:
                    raise StorageError("PREVIEW_UNAVAILABLE", f"No preview input {node_id}/{port}")
                result = self._input(scope, field, entry, node.inputs.get(port))
            else:
                output = next((p for p in entry.node.outputs if p.id == port), None)
                if not output or entry.node.not_idempotent or entry.node.is_output_node:
                    raise StorageError("PREVIEW_UNAVAILABLE", f"No read-only output {node_id}/{port}")
                if entry.node_id == "AstroPhotoFileSource":
                    source = node.inputs.get("source")
                    if not isinstance(source, str) or not source:
                        raise StorageError("SOURCE_NOT_FOUND", f"{node_id}/{port}: select a source file")
                    result = self._files(scope, port, [resolve_file(self.storage, source)])
                elif output.generated and output.type == "IMAGE_PATH":
                    result = self._calls(scope, node, entry, fields, port)
                else:
                    raise StorageError("PREVIEW_UNAVAILABLE", f"Unsupported preview output {node_id}/{port}")
            self.memo[key] = result
            return result
        finally:
            self.visiting.remove(node_id)

    def _files(self, scope, port, files):
        items = []
        for path in files:
            frame = sha256(str(path).encode()).hexdigest()[:24]
            sources = {path: revision(path)}
            key = (scope, port, frame, self.binning, sources[path])
            items.append((Call(scope, frame, path.name, None, {}, {}, sources, key, key, path), port))
        return items

    def _input(self, scope, field, entry, value):
        if isinstance(value, Link):
            return self.frames(value.node, value.port)
        if not isinstance(value, str) or not value:
            raise StorageError("SOURCE_NOT_FOUND", f"{scope}/{field.id}: connect an image or folder input")
        if entry.port_type(field) == "FOLDER_PATH":
            folder = resolve_folder(self.storage, value)
            files = sorted(checked_path(p) for p in folder.iterdir() if p.suffix.lower() in SUFFIXES and p.is_file())
        else:
            files = [resolve_file(self.storage, value)]
        return self._files(scope, field.id, files)

    def _calls(self, scope, node, entry, fields, port):
        params = {p.id: _immutable(node.inputs.get(p.id, p.default)) for p in entry.node.parameters}
        for param in entry.node.parameters:
            try:
                validate_parameter_value(entry.node, param, params[param.id])
            except ValueError as exc:
                raise StorageError("INVALID_REQUEST", str(exc)) from exc
        edges = {}
        batch = entry.node.execution.source.id if entry.batch else None
        mode = "stop"
        if entry.batch:
            policy = entry.node.execution
            mode = node.inputs.get("on_error", policy.on_error)
            if mode not in policy.error_modes:
                raise StorageError("INVALID_REQUEST", f"{entry.node_id}: invalid batch mode {mode!r}")
        for field in fields:
            value = node.inputs.get(field.id)
            if value is None and not field.required:
                continue
            if field.type not in ("IMAGE_PATH", "FOLDER_PATH"):
                params[field.id] = _immutable(value)
                continue
            items = self._input(scope, field, entry, value)
            if field.type == "IMAGE_PATH" and field.id != batch and len(items) != 1:
                raise StorageError("INVALID_REQUEST", f"Expected one frame for {field.id}, received {len(items)}")
            edges[field.id] = items
        results = []
        for index in range(len(edges[batch]) if batch else 1):
            inputs = {name: [items[index]] if name == batch else items for name, items in edges.items()}
            deps = [(call, out) for items in inputs.values() for call, out in items]
            sources = {path: rev for call, _ in deps for path, rev in call.sources.items()}
            group = (scope, node.type, self.binning, mode,
                     tuple((name, tuple((call.key, out) for call, out in items)) for name, items in inputs.items()))
            first = inputs[batch][0][0] if batch else deps[0][0] if deps else None
            sequence = any(field.type == "FOLDER_PATH" for field in fields)
            frame = first.frame if first and (batch or (len(deps) == 1 and not sequence)) else "group"
            name = first.name if first else "result.fit"
            key = group, tuple(params.items())
            results.append((Call(scope, frame, name, entry, params, inputs, sources, group, key, on_error=mode), port))
        return results


def _original_size(call, output, checkpoint):
    checkpoint()
    if call.source:
        info, _ = inspect_fits(call.source)
        return info.width, info.height
    sizes = {name: _original_size(*items[0], checkpoint) for name, items in call.inputs.items() if items}
    project = call.entry.node.output_size
    return project(output, sizes, call.params) if project else next(iter(sizes.values()))


def check_sequence_dimensions(items, checkpoint):
    """Walk the consumed sequence back through its frame-wise producers, not single-frame views."""
    while items:
        first, _ = items[0]
        if not first.entry or not first.entry.batch:
            break
        policy = first.entry.node.execution
        items = [call.inputs[policy.source.id][0] for call, _ in items]
        if policy.require_same_size:
            require_uniform_dimensions(first.entry.node_id, (
                (source.name, _original_size(source, port, checkpoint)) for source, port in items
            ))


def source_pixels(call, binning, checkpoint):
    """Read only the requested source frame at global resolution."""
    info, _ = inspect_fits(call.source)
    size = preview_dimensions(info.width, info.height, 0, resize_factor=binning)
    return (*linear_pixels(call.source, size, info, checkpoint), (0.0, display_divisor(info)))


def preview_parameters(call, geometry):
    """Map full-resolution rectangles and pixel centers only for the current invocation."""
    params = dict(call.params)
    for field in call.entry.node.parameters:
        value = params[field.id]
        if field.relative_to is None or value is None:
            continue
        (width, height), (pw, ph) = geometry[field.relative_to.id]
        if field.type == "Rect":
            x, y, w, h = value
            if x + w > width or y + h > height:
                raise StorageError("INVALID_REQUEST", f"{call.scope}/{field.id}: {value} exceeds {width}x{height}")
            left, top = x * pw // width, y * ph // height
            right = ((x + w) * pw + width - 1) // width
            bottom = ((y + h) * ph + height - 1) // height
            params[field.id] = left, top, right - left, bottom - top
        else:
            if any(x >= width or y >= height for x, y in value):
                raise StorageError("INVALID_REQUEST", f"{call.scope}/{field.id}: point outside {width}x{height}")
            params[field.id] = tuple(((2 * x + 1) * pw // (2 * width), (2 * y + 1) * ph // (2 * height)) for x, y in value)
    return params


def execute(storage, call, directory, paths, checkpoint, geometry, inherited_range):
    """Invoke the original single-frame backend in a private preview directory."""
    entry = replace(call.entry, batch=False) if call.entry.batch else call.entry
    with ExitStack() as resources:
        values = bind_inputs(entry, {**preview_parameters(call, geometry), **paths}, storage, resources, {})
        env = entry.get_env() if entry.get_env else None
        ctx = ExecutionContext(values, {}, env, checkpoint, on_error=call.on_error)
        for port in entry.node.outputs:
            if port.enabled_when and not port.enabled_when(ctx):
                continue
            if port.generated:
                if port.type != "IMAGE_PATH":
                    raise StorageError("PREVIEW_UNAVAILABLE", f"Unsupported generated port {port.id}")
                target = safe_join_workspace(directory, f"output/{port.id}/{call.frame}/image.fit")
                target.parent.mkdir(parents=True, exist_ok=True)
                ctx.destinations[port] = target
        checkpoint()
        stage = "backend"
        try:
            entry.backend(ctx)
            checkpoint()
            stage = "verify_output"
            for path in ctx.destinations.values():
                verify_image(path)
        except StorageError as exc:
            checkpoint()
            raise SkippedFrame(exc, frame_failure(exc, call.name, stage, call.on_error)) from exc
        ranges = {p.id: p.resolve_display_range(ctx, inherited_range) for p in ctx.destinations}
        return {p.id: path for p, path in ctx.destinations.items()}, ranges
