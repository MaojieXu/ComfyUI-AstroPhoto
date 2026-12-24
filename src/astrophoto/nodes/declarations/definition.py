"""Declare a node and validate its execution and component bindings."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from ..context import NodeContext
from .components import Component, Control, NumberField, PointsSelector, Preview, RectSelector, RegionsSelector, Select, Slider, Toggle
from .locales import Text
from .parameters import Parameter
from .ports import Input, Output

type ResourceAction = Literal["file", "folder", "aggregate", "extract", "select", "collect_image", "collect_folder", "matrix"]


@dataclass(frozen=True)
class Batch:
    """Select the input whose members drive batch execution."""

    source: Input[Path]
    require_same_size: bool = False


@dataclass(frozen=True)
class NodeDefinition:
    """Bind a stable node ID to its ports, controls and execution policy."""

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
    image_backend: Callable[..., NDArray[np.float32]] | None = None

    def __post_init__(self) -> None:
        """Reject inconsistent declarations before host registration."""
        names = {"astrophoto_canvas_id", "astrophoto_preview", "astrophoto_frame", "astrophoto_readonly", "astrophoto_view"}
        if (
            not self.node_id.isidentifier()
            or (self.resource is None and (not self.outputs or callable(self.backend) == callable(self.image_backend)))
            or (self.image_backend is not None and (self.resource or self.execution or len(self.inputs) != 1 or len(self.outputs) != 1))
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
            or self.execution.source.optional
            or any(p.kind != "image" for p in self.outputs)
        ):
            raise ValueError("Invalid batch source")
        resolve_components(self)


def _validate_region_controls(component: RegionsSelector, components: tuple[Component, ...]) -> None:
    """Require valid grid, filter and override bindings for one region selector."""
    controls = {item.bind for item in components if isinstance(item, Control)}
    keys = [key for key, _ in component.overrides]
    refs = [field for _, field in component.overrides]
    if component.auto_filter is not None:
        if type(component.auto_filter.default) is not bool:
            raise ValueError("Expected boolean automatic filter")
        refs.append(component.auto_filter)
    if component.grid is not None:
        if type(component.grid.default) is not int:
            raise ValueError("Expected integer region grid")
        refs.append(component.grid)
    if len(set(keys)) != len(keys) or not all(keys) or not controls.issuperset([*refs, *component.indicators]):
        raise ValueError("Invalid region control binding")
    if len(component.default_size) != 2 or any(type(n) is not int or n < 1 for n in component.default_size):
        raise ValueError("Invalid region size")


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
        if not isinstance(component, (Slider, NumberField, Toggle, Select, RectSelector, PointsSelector, RegionsSelector)):
            raise ValueError("Unsupported node component")
        parameter = component.bind
        if parameter not in node.parameters or parameter in bound:
            raise ValueError(f"Unknown or duplicate component binding for {parameter.id}")
        bound.add(parameter)
        if isinstance(component, Select) and component.labels and len(component.labels) != len(parameter.options):
            raise ValueError(f"Option labels must match {parameter.id}")
        if isinstance(component, Control) and component.visible_when:
            selector, options = component.visible_when
            valid = (
                all(type(v) is bool for v in options) if isinstance(selector.default, bool) else all(v in selector.options for v in options)
            )
            if selector not in node.parameters or selector is parameter or not options or not valid:
                raise ValueError(f"Invalid visibility condition for {parameter.id}")
        if isinstance(component, (RectSelector, PointsSelector, RegionsSelector)):
            kind = "rect" if isinstance(component, RectSelector) else "points" if isinstance(component, PointsSelector) else "regions"
            if parameter.geometry != kind or component.view not in node.components or parameter.relative_to not in component.view.sources:
                raise ValueError(f"Invalid geometry selector for {parameter.id}")
            if isinstance(component, RegionsSelector):
                _validate_region_controls(component, node.components)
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
