"""Resolve registered input objects to the values for a single backend invocation."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from ...core.errors import StorageError
from ...storage.paths import checked_path
from ..definition import Input, MultiInput, Output, Parameter, Value, validate_parameter_value
from ..registry import Registration
from .inputs import resolve_file, resolve_folder, selection_names

if TYPE_CHECKING:
    from ...app import AstroPhotoRuntime


@dataclass(frozen=True, slots=True)
class ExecutionContext:
    """One set of bindings, never shared between instances or frames."""

    values: dict[Input | Parameter, Value]
    destinations: dict[Output, Path]
    env: object
    checkpoint: Callable[[], None]
    on_error: str = "stop"
    progress: Callable[[int, int], None] = lambda _done, _total: None
    preview_scale: float = 1.0

    def __getitem__(self, key: Input | Parameter) -> Value:
        return self.values[key]

    def output_path(self, output: Output) -> str:
        """Expose only enabled generated destinations of this invocation."""
        return str(self.destinations[output])


def bind_inputs(entry: Registration, supplied: dict[str, object], storage: AstroPhotoRuntime,
                resources: ExitStack, attrs: dict[str, str]) -> dict[Input | Parameter, Value]:
    """Read host inputs by ID, resolve sources and hold immutable runs through consumption."""
    node = entry.node
    values = {}
    for port in node.inputs + node.extra_inputs:
        kind = entry.port_type(port)
        value = supplied.get(port.id)
        if isinstance(port, MultiInput):
            group = {} if value is None else value
            if not isinstance(group, dict) or len(group) > port.maximum:
                raise StorageError("INVALID_REQUEST", f"{port.id}: invalid dynamic inputs")
            ordered = []
            for key, path in group.items():
                suffix = key.split(".")[-1].removeprefix(port.prefix)
                if not suffix.isdecimal() or int(suffix) >= port.maximum or not isinstance(path, str) or not path:
                    raise StorageError("INVALID_REQUEST", f"{port.id}: invalid slot {key}")
                resources.enter_context(storage.node_results.read_execution(checked_path(path)))
                resolve = resolve_folder if kind == "FOLDER_PATH" else resolve_file
                ordered.append((int(suffix), str(resolve(storage, path))))
            values[port] = tuple(path for _, path in sorted(ordered))
            continue
        if value is None:
            if port.required:
                raise StorageError("INVALID_REQUEST", f"{entry.node_id}: missing input {port.id}")
        elif kind in ("IMAGE_PATH", "FOLDER_PATH", "ASTRO_FILE_SOURCE", "ASTRO_FOLDER_SOURCE"):
            if not isinstance(value, str) or not value:
                raise StorageError("INVALID_STORAGE_PATH", f"{entry.node_id}: {port.id} requires a file or folder reference")
            if kind in ("ASTRO_FILE_SOURCE", "ASTRO_FOLDER_SOURCE"):
                try:
                    UUID(value)
                except ValueError:
                    attrs["source_kind"] = "local_file" if kind == "ASTRO_FILE_SOURCE" else "local_folder"
                else:
                    attrs["source_kind"] = "registered_asset" if kind == "ASTRO_FILE_SOURCE" else "registered_collection"
            if Path(value).is_absolute():
                resources.enter_context(storage.node_results.read_execution(checked_path(value)))
            path = resolve_folder(storage, value) if kind in ("FOLDER_PATH", "ASTRO_FOLDER_SOURCE") else resolve_file(storage, value)
            value = str(path)
        values[port] = value
    for param in node.parameters:
        value = supplied.get(param.id, param.default)
        if param.type in ("Rect", "Points") and isinstance(value, list):
            value = tuple(tuple(point) if isinstance(point, list) else point for point in value)
        try:
            validate_parameter_value(node, param, value)
        except ValueError as exc:
            raise StorageError("INVALID_REQUEST", str(exc)) from exc
        values[param] = selection_names(value, param.type) if param.type in ("FileSelection", "FileSelections") else value
    return values
