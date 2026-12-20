"""Host-independent declarations for nodes, fields and optional batch variants."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, Protocol

if TYPE_CHECKING:
    from .components import Component

DisplayRange = tuple[float, float]
Geometry = tuple[int, int, int, int] | tuple[tuple[int, int], ...]
Value = str | bool | int | float | Geometry | tuple[str, ...] | None
Translations = Mapping[str, Mapping[str, str | tuple[str, ...]]]


@dataclass(frozen=True, eq=False, slots=True)
class Input:
    """A wired input identified by its declaration object within the node."""

    id: str
    type: str
    preview: bool = False
    required: bool = True
    display_name: str | None = None
    description: str | None = None


@dataclass(frozen=True, eq=False, slots=True)
class MultiInput(Input):
    """Bind the connected values of one native Autogrow group in slot order."""

    prefix: str = "item"
    maximum: int = 100
    required: bool = False


@dataclass(frozen=True, eq=False, slots=True)
class Output:
    """An output value, existing reference or generated file destination."""

    id: str
    type: str
    preview: bool = False
    generated: bool = False
    members: Literal["source", "aggregate", "single", "selection"] | None = None
    display_name: str | None = None
    description: str | None = None
    enabled_when: Callable[[NodeContext], bool] | None = None
    display_range: DisplayRange | Callable[[NodeContext], DisplayRange | None] | None = None

    def __post_init__(self) -> None:
        if self.display_range is not None and not callable(self.display_range):
            self._validate_range(self.display_range)

    def resolve_display_range(self, ctx: NodeContext, inherited: DisplayRange) -> DisplayRange:
        """Resolve the display scale once for this output, leaving physical samples intact."""
        value = self.display_range
        if callable(value):
            value = value(ctx)
            if value is not None:
                self._validate_range(value)
        return inherited if value is None else value

    def _validate_range(self, value: DisplayRange) -> None:
        if (not isinstance(value, tuple) or len(value) != 2
                or not all(type(v) in (int, float) and isfinite(v) for v in value)
                or value[0] >= value[1] or not isfinite(value[1] - value[0])):
            raise ValueError(f"Output {self.id}: expected a finite increasing display_range, got {value!r}")


@dataclass(frozen=True, eq=False, slots=True)
class Parameter:
    """A named algorithm setting shared by its widget and backend binding."""

    id: str
    type: str
    default: Value = None
    min: int | float | None = None
    max: int | float | None = None
    step: int | float | None = None
    options: tuple[str, ...] = ()
    relative_to: Input | None = None
    display_name: str | None = None
    description: str | None = None
    tuning: tuple[str, ...] = ()


@dataclass(frozen=True, eq=False, slots=True)
class Feedback:
    """Reserved feedback metadata without any runtime subscription."""

    id: str
    type: str


@dataclass(frozen=True, eq=False, slots=True)
class Batch:
    """Derive a directory variant for the selected image input."""

    source: Input
    native: Callable[..., object] | None = None
    on_error: Literal["stop", "skip"] = "stop"
    node_id: str | None = None
    supports_native: Callable[[NodeContext], bool] | None = None
    native_reports_frames: bool = False
    require_same_size: bool = False

    @property
    def error_modes(self) -> tuple[str, ...]:
        """Only offer skip when successes can be attributed to individual frames."""
        return ("stop", "skip") if self.native is None or self.native_reports_frames else ("stop",)


class NodeContext(Protocol):
    """Binding contract for the execution layer, never instantiated during registration."""

    @property
    def env(self) -> object: ...

    @property
    def preview_scale(self) -> float: ...

    @property
    def on_error(self) -> str: ...

    def __getitem__(self, key: Input | Parameter) -> Value: ...

    def output_path(self, output: Output) -> str: ...

    def checkpoint(self) -> None: ...

    def progress(self, done: int, total: int) -> None: ...


@dataclass(frozen=True, eq=False, slots=True, kw_only=True)
class NodeDefinition:
    """One static declaration, with instance values supplied only at execution."""

    node_id: str
    backend: Callable[[NodeContext], object]
    display_name: str = ""
    description: str = ""
    category: str = "AstroPhoto"
    inputs: tuple[Input, ...] = ()
    outputs: tuple[Output, ...] = ()
    parameters: tuple[Parameter, ...] = ()
    components: tuple[Component, ...] | None = None
    feedback: tuple[Feedback, ...] = ()
    execution: Batch | None = None
    # Compare delivered image grids within one invocation, before preview rounding.
    require_same_size: bool = False
    # Geometry-changing nodes project output dimensions without executing a full-resolution run.
    output_size: Callable[[str, dict[str, tuple[int, int]], dict], tuple[int, int]] | None = None
    translations: Translations = field(default_factory=dict)
    extra_inputs: tuple[Input, ...] = ()
    hidden: tuple[str, ...] = ()
    search_aliases: tuple[str, ...] = ()
    bind_env: Callable[[object], object] | None = None
    receipt_key: str | None = None
    is_output_node: bool = False
    not_idempotent: bool = False

    def __post_init__(self) -> None:
        translations = {}
        for locale, values in self.translations.items():
            for key, value in values.items():
                if key.endswith(".tuning"):
                    if not isinstance(value, tuple) or not all(isinstance(tip, str) for tip in value):
                        raise ValueError(f"{self.node_id}: {locale} translation {key!r} requires a tuple of hints")
                elif not isinstance(value, str):
                    raise ValueError(f"{self.node_id}: {locale} translation {key!r} requires text")
            translations[locale] = MappingProxyType(dict(values))
        object.__setattr__(self, "translations", MappingProxyType(translations))
        validate_definition(self)


def validate_definition(node: NodeDefinition) -> None:
    """Reject invalid author declarations before loading the ComfyUI adapter."""
    if not node.node_id or not callable(node.backend):
        raise ValueError(f"{node.node_id!r}: registration requires a node ID and a callable backend")
    for label, fields, expected in (
        ("input", node.inputs + node.extra_inputs, Input),
        ("parameter", node.parameters, Parameter),
        ("output", node.outputs, Output),
        ("feedback", node.feedback, Feedback),
    ):
        ids: set[str] = set()
        for item in fields:
            if not isinstance(item, expected) or not item.id or not item.type:
                raise ValueError(f"{node.node_id}: expected {label} with nonempty ID and type, got {item!r}")
            if item.id in ids:
                raise ValueError(f"{node.node_id}: duplicate {label} ID {item.id!r}")
            ids.add(item.id)
    inputs = {port.id for port in node.inputs + node.extra_inputs}
    for param in node.parameters:
        if param.id in inputs:
            raise ValueError(f"{node.node_id}: parameter {param.id!r} conflicts with an input")
        validate_parameter_value(node, param, param.default)
    for output in node.outputs:
        if output.generated and (output.id in (".", "..") or "/" in output.id or "\\" in output.id):
            raise ValueError(f"{node.node_id}: expected a single output directory name, got {output.id!r}")
        if output.generated and output.type not in {"IMAGE_PATH", "FOLDER_PATH"}:
            raise ValueError(f"{node.node_id}: generated output {output.id!r} needs a path, got {output.type}")
    for port in node.inputs:
        if isinstance(port, MultiInput) and (port.type not in ("IMAGE_PATH", "FOLDER_PATH")
                                             or port.maximum < 1 or not port.prefix):
            raise ValueError(f"{node.node_id}: invalid dynamic group {port.id}")
    if node.receipt_key and (node.outputs or not node.is_output_node):
        raise ValueError(f"{node.node_id}: submission receipt requires a terminal node without outputs")
    batch = node.execution
    if type(node.require_same_size) is not bool:
        raise ValueError(f"{node.node_id}: require_same_size must be a boolean")
    if "astrophoto_result_scope" in inputs or any(p.id == "astrophoto_result_scope" for p in node.parameters):
        raise ValueError(f"{node.node_id}: astrophoto_result_scope is reserved for result ownership")
    if batch is not None:
        if not isinstance(batch, Batch):
            raise ValueError(f"{node.node_id}: expected a Batch policy, got {batch!r}")
        if type(batch.require_same_size) is not bool:
            raise ValueError(f"{node.node_id}: require_same_size must be a boolean")
        if batch.source not in node.inputs or batch.source.type != "IMAGE_PATH":
            raise ValueError(f"{node.node_id}: batch source must be a declared IMAGE_PATH input, got {batch.source!r}")
        if batch.on_error not in batch.error_modes or (batch.native is not None and not callable(batch.native)):
            raise ValueError(f"{node.node_id}: invalid batch policy {batch!r}")
        if "on_error" in inputs or any(p.id == "on_error" for p in node.parameters):
            raise ValueError(f"{node.node_id}: on_error is reserved for batch execution")
        if not node.outputs or any(not p.generated or p.type != "IMAGE_PATH" for p in node.outputs):
            raise ValueError(f"{node.node_id}: a frame batch needs generated IMAGE_PATH outputs")
        if batch.supports_native is not None and (batch.native is None or not callable(batch.supports_native)):
            raise ValueError(f"{node.node_id}: supports_native requires a native batch callback")


def validate_parameter_value(node: NodeDefinition, param: Parameter, value: object) -> None:
    """Apply the field's constraints to both its default and actual host values."""
    label = f"{node.node_id}: parameter {param.id!r} ({param.type})"
    if param.type in ("FileSelection", "FileSelections", "ImportCatalog"):
        if param.type != "ImportCatalog" and (param.relative_to not in node.inputs or param.relative_to.type != "FOLDER_PATH"):
            raise ValueError(f"{label} requires a folder input")
        if not isinstance(value, str):
            raise ValueError(f"{label} requires a widget string")
        return
    if param.type not in ("Float", "Int", "String", "Boolean", "Combo", "Rect", "Points"):
        raise ValueError(f"{label} has no supported parameter widget")
    if not isinstance(param.tuning, tuple) or not all(isinstance(tip, str) for tip in param.tuning):
        raise ValueError(f"{label} requires a tuple of tuning hints")
    if param.type in ("Rect", "Points"):
        if param.relative_to not in node.inputs + node.extra_inputs:
            raise ValueError(f"{label} needs a declared input as coordinate reference, got {param.relative_to!r}")
        points = (value,) if param.type == "Rect" else value
        size = 4 if param.type == "Rect" else 2
        if value is not None and (
            not isinstance(points, tuple)
            or any(not isinstance(p, tuple) or len(p) != size or any(type(x) is not int or x < 0 for x in p) for p in points)
            or (param.type == "Rect" and (not value[2] or not value[3]))
        ):
            raise ValueError(f"{label} has invalid coordinates {value!r}")
    elif param.relative_to is not None:
        raise ValueError(f"{label} cannot use a coordinate reference")
    if param.type in ("Float", "Int"):
        kinds = (int, float) if param.type == "Float" else (int,)
        for name, number in (("value", value), ("min", param.min), ("max", param.max), ("step", param.step)):
            if number is None and name != "value":
                continue
            if type(number) not in kinds or not isfinite(number):
                raise ValueError(f"{label} requires a finite {name}, got {number!r}")
        if param.step is not None and param.step <= 0:
            raise ValueError(f"{label} requires a positive step, got {param.step}")
        if (param.min is not None and value < param.min) or (param.max is not None and value > param.max):
            raise ValueError(f"{label} value {value!r} outside [{param.min}, {param.max}]")
    elif any(limit is not None for limit in (param.min, param.max, param.step)):
        raise ValueError(f"{label} cannot have numeric bounds or a step")
    if param.type == "Combo":
        if not param.options or value not in param.options:
            raise ValueError(f"{label} value {value!r} must be one of {param.options!r}")
    elif param.options:
        raise ValueError(f"{label} cannot have combo options")
    if (param.type == "Boolean" and type(value) is not bool) or (param.type == "String" and not isinstance(value, str)):
        raise ValueError(f"{label} has incompatible value {value!r}")
