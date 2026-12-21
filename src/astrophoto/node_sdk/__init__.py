"""Host-independent node authoring API."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from math import isfinite
from pathlib import Path
from typing import Any, Literal, cast

type ResourceAction = Literal["file", "folder", "aggregate", "extract", "select", "collect_image", "collect_folder"]
type ResourceControl = Literal["file-source", "folder-source", "member", "members", "image-catalog", "folder-catalog"]


@dataclass(frozen=True)
class Text:
    en: str
    zh: str


@dataclass(frozen=True, eq=False)
class Input[T]:
    id: str
    kind: Literal["image", "sequence", "folder"]
    label: Text
    prefix: str | None = None

    @staticmethod
    def image(id: str, *, label: Text) -> "Input[Path]":
        return Input(id, "image", label)

    @staticmethod
    def sequence(id: str, *, label: Text) -> "Input[tuple[Path, ...]]":
        return Input(id, "sequence", label)


@dataclass(frozen=True, eq=False)
class Output:
    id: str
    label: Text
    kind: Literal["image", "sequence", "folder"] = "image"

    members: int = 1
    display_range: tuple[float, float] | None = None

    def __post_init__(self) -> None:
        if self.display_range is not None:
            low, high = self.display_range
            if not (isfinite(low) and isfinite(high) and low < high):
                raise ValueError(f"Invalid display range for {self.id}")

    @classmethod
    def sequence(cls, id: str, *, label: Text, members: int, display_range: tuple[float, float] | None = None) -> "Output":
        if members < 1:
            raise ValueError(id)
        return cls(id, label, "sequence", members, display_range)

    @classmethod
    def image(cls, id: str, *, label: Text, display_range: tuple[float, float] | None = None) -> "Output":
        return cls(id, label, display_range=display_range)


type Rect = tuple[int, int, int, int]
type Points = tuple[tuple[int, int], ...]


@dataclass(frozen=True, eq=False)
class Parameter[T]:
    id: str
    label: Text
    default: T
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: tuple[str, ...] = ()
    description: Text | None = None
    geometry: Literal["rect", "points"] | None = None
    relative_to: Input[Any] | None = None
    resource: ResourceControl | None = None

    @staticmethod
    def rect(id: str, *, label: Text, relative_to: Input[Path], description: Text | None = None) -> "Parameter[Rect | None]":
        return Parameter(id, label, None, description=description, geometry="rect", relative_to=relative_to)

    @staticmethod
    def points(id: str, *, label: Text, relative_to: Input[Path], description: Text | None = None) -> "Parameter[Points | None]":
        return Parameter(id, label, None, description=description, geometry="points", relative_to=relative_to)

    @staticmethod
    def integer(
        id: str,
        *,
        label: Text,
        default: int,
        min: int | None = None,
        max: int | None = None,
        step: int = 1,
        description: Text | None = None,
    ) -> "Parameter[int]":
        if type(default) is not int:
            raise ValueError(id)
        return Parameter(id, label, default, min, max, step, description=description)

    @staticmethod
    def boolean(id: str, *, label: Text, default: bool, description: Text | None = None) -> "Parameter[bool]":
        if type(default) is not bool:
            raise ValueError(id)
        return Parameter(id, label, default, description=description)

    @staticmethod
    def choice(id: str, *, label: Text, default: str, options: tuple[str, ...], description: Text | None = None) -> "Parameter[str]":
        return Parameter(id, label, default, options=options, description=description)

    @staticmethod
    def float(
        id: str,
        *,
        label: Text,
        default: float,
        min: float | None = None,
        max: float | None = None,
        step: float = 0.01,
        description: Text | None = None,
    ) -> "Parameter[float]":
        if type(default) not in (int, float):
            raise ValueError(id)
        return Parameter(id, label, float(default), min, max, step, description=description)

    def __post_init__(self) -> None:
        if self.resource is not None:
            if not isinstance(self.default, str) or self.geometry is not None:
                raise ValueError(f"Invalid resource field {self.id}")
        elif self.geometry is not None:
            if self.default is not None or self.relative_to is None or self.relative_to.kind != "image":
                raise ValueError(f"Invalid geometry parameter {self.id}")
        elif self.relative_to is not None:
            raise ValueError(f"Unexpected geometry reference for {self.id}")
        elif isinstance(self.default, str):
            if self.default not in self.options or len(set(self.options)) != len(self.options):
                raise ValueError(self.id)
        elif type(self.default) in (int, float):
            value = cast(float, self.default)
            if (
                not all(isfinite(x) for x in (self.min, self.max, self.step, value) if x is not None)
                or (self.min is not None and self.min > value)
                or (self.max is not None and self.max < value)
                or (self.step is not None and self.step <= 0)
            ):
                raise ValueError(self.id)


@dataclass(frozen=True)
class Batch:
    source: Input[Path]
    require_same_size: bool = False


@dataclass(frozen=True, eq=False, init=False)
class Preview:
    sources: tuple[Input[Any] | Output, ...]
    default: Input[Any] | Output

    def __init__(self, *sources: Input[Any] | Output, default: Input[Any] | Output | None = None) -> None:
        if not sources or len(set(sources)) != len(sources) or (default is not None and default not in sources):
            raise ValueError("Invalid preview sources")
        object.__setattr__(self, "sources", sources)
        object.__setattr__(self, "default", sources[0] if default is None else default)


@dataclass(frozen=True, eq=False)
class Slider:
    bind: Parameter[int] | Parameter[float]


@dataclass(frozen=True, eq=False)
class NumberField:
    bind: Parameter[int] | Parameter[float]


@dataclass(frozen=True, eq=False)
class Toggle:
    bind: Parameter[bool]


@dataclass(frozen=True, eq=False)
class Select:
    bind: Parameter[str]


@dataclass(frozen=True, eq=False)
class RectSelector:
    view: Preview
    bind: Parameter[Rect | None]
    crop_output: Output | None = None


@dataclass(frozen=True, eq=False)
class PointsSelector:
    view: Preview
    bind: Parameter[Points | None]


type Component = Preview | Slider | NumberField | Toggle | Select | RectSelector | PointsSelector


@dataclass(frozen=True)
class Geometry:
    original_size: tuple[int, int]
    current_size: tuple[int, int]

    @property
    def scale_x(self) -> float:
        return self.current_size[0] / self.original_size[0]

    @property
    def scale_y(self) -> float:
        return self.current_size[1] / self.original_size[1]


@dataclass
class NodeContext:
    values: Mapping[Input[Any] | Parameter[Any], object]
    paths: Mapping[Output, tuple[Path, ...]]
    env: Any
    compute_factor: int
    checkpoint: Callable[[], None]
    geometry: dict[Input[Any], Geometry] = field(default_factory=dict)
    input_ranges: dict[Input[Any], tuple[float, float]] = field(default_factory=dict)

    def __getitem__[T](self, field: Input[T] | Parameter[T]) -> T:
        return cast(T, self.values[field])

    def output_path(self, port: Output, index: int = 0) -> Path:
        return self.paths[port][index]


@dataclass(frozen=True)
class NodeDefinition:
    node_id: str
    title: Text
    outputs: tuple[Output, ...]
    backend: Callable[[NodeContext], None] | None
    description: Text = Text("", "")
    inputs: tuple[Input[Any], ...] = ()
    parameters: tuple[Parameter[Any], ...] = ()
    execution: Batch | None = None
    components: tuple[Component, ...] | None = None
    category: Text | None = None
    resource: ResourceAction | None = None
    terminal: bool = False

    def __post_init__(self) -> None:
        names = {"astrophoto_canvas_id", "astrophoto_preview", "astrophoto_frame", "astrophoto_readonly"}
        if (
            not self.node_id.isidentifier()
            or (self.resource is None and (not self.outputs or not callable(self.backend)))
            or (self.resource is not None and (self.backend is not None or self.execution is not None or self.components is None))
        ):
            raise ValueError(self.node_id)
        fields: tuple[Input[Any] | Parameter[Any], ...] = (*self.inputs, *self.parameters)
        for declaration in fields:
            if not declaration.id.isidentifier() or declaration.id in names:
                raise ValueError(declaration.id)
            names.add(declaration.id)
        if len({p.id for p in self.outputs}) != len(self.outputs) or any(not p.id.isidentifier() for p in self.outputs):
            raise ValueError("Invalid output identifiers")
        for text in (self.title, *(f.label for f in (*fields, *self.outputs))):
            if not text.en.strip() or not text.zh.strip():
                raise ValueError("Missing translation")
        for parameter in self.parameters:
            if parameter.relative_to is not None and parameter.relative_to not in self.inputs:
                label = "geometry" if parameter.geometry else "input"
                raise ValueError(f"Unknown {label} reference for {parameter.id}")
        if self.execution and (
            self.execution.source not in self.inputs
            or self.execution.source.kind != "image"
            or any(p.kind != "image" for p in self.outputs)
        ):
            raise ValueError("Invalid batch source")
        resolve_components(self)


def resolve_components(node: NodeDefinition) -> tuple[Component, ...]:
    """Resolve ordered descriptors against the original declaration fields."""
    sources: tuple[Input[Any] | Output, ...] = (*node.inputs, *node.outputs)
    if node.components is None:
        return (Preview(*sources, default=node.outputs[0]),)

    views: set[Preview] = set()
    bound: set[Parameter[Any]] = set()
    for component in node.components:
        if isinstance(component, Preview):
            if component in views or any(source not in sources for source in component.sources):
                raise ValueError("Duplicate preview or unknown preview source")
            views.add(component)
            continue
        if not isinstance(component, (Slider, NumberField, Toggle, Select, RectSelector, PointsSelector)):
            raise ValueError("Unsupported node component")
        parameter = component.bind
        if parameter not in node.parameters or parameter in bound:
            raise ValueError(f"Unknown or duplicate component binding for {parameter.id}")
        bound.add(parameter)
        if isinstance(component, (RectSelector, PointsSelector)):
            kind = "rect" if isinstance(component, RectSelector) else "points"
            if parameter.geometry != kind or component.view not in node.components or parameter.relative_to not in component.view.sources:
                raise ValueError(f"Invalid geometry selector for {parameter.id}")
            if isinstance(component, RectSelector) and (crop := component.crop_output) is not None:
                if crop.kind != "image" or crop not in node.outputs or crop not in component.view.sources:
                    raise ValueError(f"Invalid crop output for {parameter.id}")
        elif isinstance(component, (Slider, NumberField)):
            if type(parameter.default) not in (int, float):
                raise ValueError(f"Expected a numeric parameter for {parameter.id}")
        elif isinstance(component, Toggle):
            if type(parameter.default) is not bool:
                raise ValueError(f"Expected a Boolean parameter for {parameter.id}")
        elif not isinstance(parameter.default, str):
            raise ValueError(f"Expected a choice parameter for {parameter.id}")
    return node.components


@dataclass(frozen=True)
class SoftwareBundle:
    id: str
    name: Text
    description: Text
    nodes: tuple[NodeDefinition, ...]
    get_env: Callable[[], object] = lambda: None
    enabled_by_default: bool = True


@dataclass(frozen=True)
class Registration:
    node: NodeDefinition
    bundle: SoftwareBundle
    batch: bool = False

    @property
    def components(self) -> tuple[Component, ...]:
        return resolve_components(self.node)

    @property
    def inputs(self) -> tuple[Input[Any], ...]:
        policy = self.node.execution
        return tuple(replace(f, kind="sequence") if self.batch and policy and f is policy.source else f for f in self.node.inputs)

    @property
    def outputs(self) -> tuple[Output, ...]:
        return tuple(replace(p, kind="sequence") for p in self.node.outputs) if self.batch else self.node.outputs

    def locale(self) -> dict[str, object]:
        fields: tuple[Input[Any] | Parameter[Any], ...] = (*self.node.inputs, *self.node.parameters)
        return {
            "display_name": self.node.title.zh,
            "description": self.node.description.zh,
            "inputs": {
                f.id: {"name": f.label.zh, **({"tooltip": f.description.zh} if isinstance(f, Parameter) and f.description else {})}
                for f in fields
            },
            "outputs": {str(i): {"name": p.label.zh} for i, p in enumerate(self.outputs)},
        }


def register(*bundles: SoftwareBundle) -> tuple[Registration, ...]:
    entries: dict[str, Registration] = {}
    if len({bundle.id for bundle in bundles}) != len(bundles):
        raise ValueError("Duplicate software ID")
    for bundle in bundles:
        for node in bundle.nodes:
            for batch in (False, True) if node.execution else (False,):
                variant = (
                    replace(node, node_id=node.node_id + "Batch", title=Text("Batch " + node.title.en, "批量" + node.title.zh))
                    if batch
                    else node
                )
                if variant.node_id in entries:
                    raise ValueError(variant.node_id)
                entries[variant.node_id] = Registration(variant, bundle, batch)
    return tuple(entries.values())
