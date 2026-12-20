"""Resolve node components against declaration objects before exporting field IDs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from .definition import Input, NodeDefinition, Output, Parameter


@dataclass(frozen=True, eq=False, slots=True)
class _Control:
    bind: Parameter
    accepts: ClassVar[tuple[str, ...]]


class Slider(_Control):
    """Adjust a numeric parameter."""

    accepts = ("Float", "Int")


class NumberField(_Control):
    """Edit a numeric parameter directly."""

    accepts = ("Float", "Int")


class Select(_Control):
    """Select a declared combo option."""

    accepts = ("Combo",)


class Toggle(_Control):
    """Switch a Boolean parameter."""

    accepts = ("Boolean",)


@dataclass(frozen=True, eq=False, slots=True, init=False)
class Preview:
    """Display one or more ordered input and output sources."""

    sources: tuple[Input | Output, ...]
    default: Input | Output | None

    def __init__(self, *sources: Input | Output, default: Input | Output | None = None):
        object.__setattr__(self, "sources", sources)
        object.__setattr__(self, "default", default)


@dataclass(frozen=True, eq=False, slots=True)
class RectSelector:
    """Edit a rectangle on its parameter's reference input."""

    view: Preview
    bind: Parameter
    crop_output: Output | None = None
    accepts = ("Rect",)


@dataclass(frozen=True, eq=False, slots=True)
class PointsSelector:
    """Edit sampling points on their reference input."""

    view: Preview
    bind: Parameter
    accepts = ("Points",)


Component = Slider | NumberField | Select | Toggle | Preview | RectSelector | PointsSelector


def resolve_components(node: NodeDefinition) -> tuple[Component, ...]:
    """Resolve defaults and check ownership by identity, never by field name."""
    sources = tuple(port for port in node.inputs + node.extra_inputs + node.outputs if port.preview)
    components = node.components
    if components is None:
        return (Preview(*sources),) if sources else ()

    bound: set[Parameter] = set()
    viewers: set[Preview] = set()
    for index, component in enumerate(components):
        label = f"{node.node_id}: component {index} ({type(component).__name__})"
        if isinstance(component, Preview):
            if component in viewers:
                raise ValueError(f"{label} reuses a Preview object already mounted in this node")
            viewers.add(component)
            if not component.sources or len(set(component.sources)) != len(component.sources):
                raise ValueError(f"{label} requires distinct preview sources, got {component.sources!r}")
            for source in component.sources:
                if source not in sources:
                    raise ValueError(f"{label} expected a preview-enabled port of this node, got {source!r}")
            if component.default is not None and component.default not in component.sources:
                raise ValueError(f"{label} default {component.default!r} is not among its sources")
            continue
        if not isinstance(component, (_Control, RectSelector, PointsSelector)):
            raise ValueError(f"{label} is not a supported component")
        param = component.bind
        if param not in node.parameters or param.type not in component.accepts:
            raise ValueError(f"{label} expected a declared parameter of type {component.accepts}, got {param!r}")
        if param in bound:
            raise ValueError(f"{label} duplicates the control for {param.id!r}")
        bound.add(param)
        if isinstance(component, (RectSelector, PointsSelector)):
            if not isinstance(component.view, Preview) or component.view not in components:
                raise ValueError(f"{label} editor for {param.id!r} references a missing Preview")
            if param.relative_to not in component.view.sources:
                raise ValueError(f"{label} Preview lacks the coordinate reference for {param.id!r}")
            if isinstance(component, RectSelector) and component.crop_output is not None:
                target = component.crop_output
                if target not in node.outputs or target not in component.view.sources or target.type != "IMAGE_PATH":
                    raise ValueError(f"{label} crop_output must be an image output of this Preview")
                if param.relative_to not in node.inputs or param.relative_to.type != "IMAGE_PATH":
                    raise ValueError(f"{label} cropping requires an image input")
    return components


def component_config(components: tuple[Component, ...]) -> list[dict[str, object]]:
    """Export resolved bindings without runtime objects or widget indices."""
    views = [component for component in components if isinstance(component, Preview)]
    names = {view: "viewer" if i == 0 else f"viewer_{i + 1}" for i, view in enumerate(views)}
    result = []
    for component in components:
        record: dict[str, object] = {"type": type(component).__name__}
        if isinstance(component, Preview):
            sources = [{"direction": "input" if isinstance(port, Input) else "output", "port": port.id}
                       for port in component.sources]
            selected = component.sources.index(component.default) if component.default is not None else 0
            record.update(id=names[component], sources=sources, default=sources[selected])
        else:
            record["bind"] = component.bind.id
            if isinstance(component, (RectSelector, PointsSelector)):
                record["view"] = names[component.view]
                if isinstance(component, RectSelector) and component.crop_output is not None:
                    record["crop_output"] = component.crop_output.id
        result.append(record)
    return result
