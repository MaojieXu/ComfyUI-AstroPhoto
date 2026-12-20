"""Host-independent node authoring API."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from math import isfinite
from pathlib import Path
from typing import Any, Literal, cast


@dataclass(frozen=True)
class Text:
    en: str
    zh: str


@dataclass(frozen=True, eq=False)
class Input[T]:
    id: str
    kind: Literal["image", "sequence"]
    label: Text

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
    kind: Literal["image", "sequence"] = "image"

    members: int = 1

    @classmethod
    def sequence(cls, id: str, *, label: Text, members: int) -> "Output":
        if members < 1:
            raise ValueError(id)
        return cls(id, label, "sequence", members)

    @classmethod
    def image(cls, id: str, *, label: Text) -> "Output":
        return cls(id, label)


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
        if isinstance(self.default, str):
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


@dataclass(frozen=True, init=False)
class Preview:
    ports: tuple[Output, ...]
    default: Output

    def __init__(self, *ports: Output, default: Output | None = None):
        if not ports or len(set(ports)) != len(ports) or (default and default not in ports):
            raise ValueError("Invalid preview ports")
        object.__setattr__(self, "ports", ports)
        object.__setattr__(self, "default", default or ports[0])


@dataclass
class NodeContext:
    values: Mapping[Input[Any] | Parameter[Any], object]
    paths: Mapping[Output, tuple[Path, ...]]
    env: Any
    compute_factor: int
    checkpoint: Callable[[], None]

    def __getitem__[T](self, field: Input[T] | Parameter[T]) -> T:
        return cast(T, self.values[field])

    def output_path(self, port: Output, index: int = 0) -> Path:
        return self.paths[port][index]


@dataclass(frozen=True)
class NodeDefinition:
    node_id: str
    title: Text
    outputs: tuple[Output, ...]
    backend: Callable[[NodeContext], None]
    description: Text = Text("", "")
    inputs: tuple[Input[Any], ...] = ()
    parameters: tuple[Parameter[Any], ...] = ()
    execution: Batch | None = None
    preview: Preview | None = None

    def __post_init__(self) -> None:
        names = {"astrophoto_canvas_id", "astrophoto_preview"}
        if not self.node_id.isidentifier() or not self.outputs or not callable(self.backend):
            raise ValueError(self.node_id)
        fields: tuple[Input[Any] | Parameter[Any] | Output, ...] = (*self.inputs, *self.parameters, *self.outputs)
        for field in fields:
            if not field.id.isidentifier() or field.id in names:
                raise ValueError(field.id)
            names.add(field.id)
        for text in (self.title, *(f.label for f in fields)):
            if not text.en.strip() or not text.zh.strip():
                raise ValueError("Missing translation")
        if self.preview and not set(self.preview.ports).issubset(self.outputs):
            raise ValueError("Unknown preview source")
        if self.execution and (
            self.execution.source not in self.inputs
            or self.execution.source.kind != "image"
            or any(p.kind != "image" for p in self.outputs)
        ):
            raise ValueError("Invalid batch source")


@dataclass(frozen=True)
class SoftwareBundle:
    nodes: tuple[NodeDefinition, ...]
    get_env: Callable[[], object] = lambda: None


@dataclass(frozen=True)
class Registration:
    node: NodeDefinition
    get_env: Callable[[], object]
    batch: bool = False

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
                entries[variant.node_id] = Registration(variant, bundle.get_env, batch)
    return tuple(entries.values())
