from dataclasses import dataclass
from typing import Any

from .parameters import Parameter, Points, Rect
from .ports import Input, Output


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
