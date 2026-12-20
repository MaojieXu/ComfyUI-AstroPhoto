"""Resolve a preview target to a minimal graph of independent frame calculations."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

from ...assets.fits import SUFFIXES, inspect_fits, preview_dimensions
from ...core.errors import StorageError
from ...storage.aggregation import collection_names
from ...storage.manager import fingerprint, source_stat
from ...storage.node_results import tab_node_scope
from ...storage.paths import checked_path, safe_join_workspace
from ..definition import validate_parameter_value
from ..execution.batch import FrameFailure, frame_failure, require_uniform_dimensions, verify_image
from ..execution.context import ExecutionContext, bind_inputs
from ..execution.inputs import resolve_file, resolve_folder, selection_names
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
    delivery: tuple[str, str, str] | None = None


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
        # Keep one reference per producer in the request, never in cached frame versions.
        self.batch_inputs: dict[str, list[tuple[Call, str]]] = {}
        self.sequences: dict[str, list[tuple[Call, str]]] = {}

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
            software = getattr(self.storage, "software", None)
            if software is not None:
                software.check(entry.bundle_id)
            scope = tab_node_scope(self.tab, node_id)
            fields = entry.node.inputs + entry.node.extra_inputs
            if direction == "input":
                field = next((p for p in fields if p.id == port and p.preview), None)
                if not field:
                    raise StorageError("PREVIEW_UNAVAILABLE", f"No preview input {node_id}/{port}")
                result = self._input(node_id, field, entry, node.inputs.get(port))
            else:
                output = next((p for p in entry.node.outputs if p.id == port), None)
                if output and output.members:
                    result = self._members(node_id, scope, node, entry, output)
                elif not output or entry.node.not_idempotent or entry.node.is_output_node:
                    raise StorageError("PREVIEW_UNAVAILABLE", f"No read-only output {node_id}/{port}")
                elif output.generated and output.type == "IMAGE_PATH":
                    result = self._calls(node_id, scope, node, entry, fields, port)
                else:
                    raise StorageError("PREVIEW_UNAVAILABLE", f"Unsupported preview output {node_id}/{port}")
            self.memo[key] = result
            return result
        finally:
            self.visiting.remove(node_id)

    def _members(self, node_id, scope, node, entry, output):
        fields = entry.node.inputs
        if output.members == "source":
            field = fields[0]
            value = node.inputs.get(field.id)
            if not isinstance(value, str) or not value:
                raise StorageError("SOURCE_NOT_FOUND", f"{scope}: select a file or folder")
            if output.type == "IMAGE_PATH":
                return self._files(scope, output.id, [resolve_file(self.storage, value)])
            folder = resolve_folder(self.storage, value)
            return self._files(scope, output.id, self._directory(folder))
        if output.members == "aggregate":
            unique = {}
            for field in fields:
                links = node.inputs.get(field.id, ())
                if not isinstance(links, (tuple, list)) or len(links) > field.maximum:
                    raise StorageError("INVALID_REQUEST", f"{scope}: invalid group {field.id}")
                for link in links:
                    if not isinstance(link, Link):
                        raise StorageError("INVALID_REQUEST", f"{scope}: expected a link for {field.id}")
                    members = self.frames(link.node, link.port)
                    if field.type == "FOLDER_PATH":
                        members = sorted(members, key=lambda item: (item[0].name.casefold(), item[0].name))
                    for call, port in members:
                        identity = call.delivery or call.source or (call.scope, port, call.frame)
                        unique.setdefault(identity, (call, port))
            if not unique:
                raise StorageError("SOURCE_NOT_FOUND", f"{scope}: no input files")
            names = collection_names([
                Path("image.fit") if call.entry and not call.entry.batch and not call.delivery else Path(call.name)
                for call, _ in unique.values()
            ])
            items = []
            for (call, port), name in zip(unique.values(), names, strict=True):
                # Materialized copies have distinct logical paths even when they share pixels.
                frame = sha256(repr((call.delivery, call.scope, port, call.frame)).encode()).hexdigest()[:24]
                items.append((replace(call, name=name, frame=frame, delivery=(scope, output.id, name)), port))
            return items
        field = fields[0]
        items = self._input(node_id, field, entry, node.inputs.get(field.id))
        param = entry.node.parameters[0]
        names = selection_names(node.inputs.get(param.id), param.type)
        available = {call.name: (call, port) for call, port in items}
        missing = [name for name in names if name not in available]
        if missing:
            raise StorageError("INVALID_REQUEST", f"Selected files missing: {missing}")
        if output.members == "single":
            return [available[names[0]]]
        selected = []
        for name in names:
            call, port = available[name]
            selected.append((replace(call, delivery=(scope, output.id, name)), port))
        return selected

    @staticmethod
    def _directory(folder):
        try:
            return sorted((checked_path(p) for p in folder.iterdir() if p.is_file()),
                          key=lambda p: (p.name.casefold(), p.name))
        except OSError as exc:
            code = "SOURCE_NOT_FOUND" if isinstance(exc, (FileNotFoundError, NotADirectoryError)) else "SOURCE_UNREADABLE"
            raise StorageError(code, f"Cannot list preview folder {folder.name}: {exc.strerror}") from exc

    def _files(self, scope, port, files):
        items = []
        for path in files:
            frame = sha256(str(path).encode()).hexdigest()[:24]
            sources = {path: revision(path)}
            key = (scope, port, frame, self.binning, sources[path])
            items.append((Call(scope, frame, path.name, None, {}, {}, sources, key, key, path), port))
        return items

    def _input(self, node_id, field, entry, value):
        if isinstance(value, Link):
            items = self.frames(value.node, value.port)
            if any(p.members == "selection" for p in entry.node.outputs):
                return items
            return image_members(items)
        if not isinstance(value, str) or not value:
            raise StorageError("SOURCE_NOT_FOUND", f"{node_id}/{field.id}: connect an image or folder input",
                               details={"missing_node": node_id, "missing_port": field.id})
        if entry.port_type(field) == "FOLDER_PATH":
            folder = resolve_folder(self.storage, value)
            files = self._directory(folder)
            if not any(p.members == "selection" for p in entry.node.outputs):
                files = [p for p in files if p.suffix.lower() in SUFFIXES]
        else:
            files = [resolve_file(self.storage, value)]
        return self._files(tab_node_scope(self.tab, node_id), field.id, files)

    def _calls(self, node_id, scope, node, entry, fields, port):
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
            items = self._input(node_id, field, entry, value)
            if field.type == "IMAGE_PATH" and field.id != batch and len(items) != 1:
                raise StorageError("INVALID_REQUEST", f"Expected one frame for {field.id}, received {len(items)}")
            edges[field.id] = items
            if field.id == batch:
                self.batch_inputs[scope] = items
            elif field.type == "FOLDER_PATH":
                self.sequences.setdefault(scope, []).extend(items)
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

    def check_sequence_dimensions(self, consumers: set[str], checkpoint, delivered_size):
        """Check each batch's own input before using even a cached aggregate."""
        if not self.batch_inputs:
            return
        visited = set()
        def check(items):
            for call, _ in items:
                if call.scope in visited or call.scope not in self.batch_inputs:
                    continue
                visited.add(call.scope)
                sources = self.batch_inputs[call.scope]
                check(sources)
                if call.entry.node.execution.require_same_size:
                    require_uniform_dimensions(call.entry.node_id, (
                        (source.name, size) for source, port in sources
                        if (size := _original_size(source, port, checkpoint, delivered_size)) is not None
                    ))

        for scope in consumers:
            check(self.sequences[scope])


def image_members(items):
    """Keep ordinary files in collections but exclude them from FITS computation."""
    return [(call, port) for call, port in items if not call.source or call.source.suffix.lower() in SUFFIXES]


def _original_size(call, output, checkpoint, delivered_size):
    checkpoint()
    if call.on_error == "skip":
        return delivered_size(call, output)
    if call.source:
        info, _ = inspect_fits(call.source)
        return info.width, info.height
    sizes = {name: _original_size(*items[0], checkpoint, delivered_size) for name, items in call.inputs.items() if items}
    if None in sizes.values():
        return None
    project = call.entry.node.output_size
    return project(output, sizes, call.params) if project else next(iter(sizes.values()))


def source_pixels(call, binning, checkpoint):
    """Read only the requested source frame at global resolution."""
    info, _ = inspect_fits(call.source)
    size = preview_dimensions(info.width, info.height, 0, resize_factor=binning)
    return (*linear_pixels(call.source, size, info, checkpoint), (0.0, display_divisor(info)))


def preview_rect(area, original, dimensions, label):
    """Use the same outward-rounded pixel bounds for computation and display."""
    width, height = original
    pw, ph = dimensions
    x, y, w, h = area or (0, 0, width, height)
    if x + w > width or y + h > height:
        raise StorageError("INVALID_REQUEST", f"{label}: {area} exceeds {width}x{height}")
    left, top = x * pw // width, y * ph // height
    right = ((x + w) * pw + width - 1) // width
    bottom = ((y + h) * ph + height - 1) // height
    return left, top, right - left, bottom - top


def preview_parameters(call, geometry):
    """Map full-resolution rectangles and pixel centers only for the current invocation."""
    params = dict(call.params)
    for field in call.entry.node.parameters:
        value = params[field.id]
        if field.relative_to is None or value is None:
            continue
        (width, height), (pw, ph) = geometry[field.relative_to.id]
        if field.type == "Rect":
            params[field.id] = preview_rect(value, (width, height), (pw, ph), f"{call.scope}/{field.id}")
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
        scale = 1.0
        if geometry:
            (width, height), (pw, ph) = next(iter(geometry.values()))
            scale = (pw / width + ph / height) / 2
        ctx = ExecutionContext(values, {}, env, checkpoint, on_error=call.on_error, preview_scale=scale)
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
