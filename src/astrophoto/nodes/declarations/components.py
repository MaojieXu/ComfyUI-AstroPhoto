"""Describe node controls and their preview coordinate sources."""

from dataclasses import dataclass
from typing import Any

from .locales import Text
from .parameters import Parameter, Points, Rect, Regions
from .ports import Input, Output


@dataclass(frozen=True, eq=False, init=False)
class Preview:
    """Expose previewable ports and the initial display mode."""

    sources: tuple[Input[Any] | Output, ...]
    default: Input[Any] | Output
    linear_display: bool

    def __init__(self, *sources: Input[Any] | Output, default: Input[Any] | Output | None = None, linear_display: bool = False) -> None:
        """Select a default preview source from the supplied ports.

        Args:
            sources: Previewable input and output ports in display order.
            default: Initial preview port, or the first source when omitted.
            linear_display: Whether the viewer should avoid nonlinear display stretching.
        """
        if not sources or len(set(sources)) != len(sources) or (default is not None and default not in sources):
            raise ValueError("Invalid preview sources")
        object.__setattr__(self, "sources", sources)
        object.__setattr__(self, "default", sources[0] if default is None else default)
        object.__setattr__(self, "linear_display", linear_display)


@dataclass(frozen=True, eq=False, kw_only=True)
class Control:
    """Associate a node control with its parameter."""

    advanced: bool = False
    group: Text | None = None
    visible_when: tuple[Parameter[str], tuple[str, ...]] | tuple[Parameter[bool], tuple[bool, ...]] | None = None


@dataclass(frozen=True, eq=False)
class Slider(Control):
    """Render a stepped numeric control."""

    bind: Parameter[int] | Parameter[float]


@dataclass(frozen=True, eq=False)
class NumberField(Control):
    """Request direct numeric entry for a parameter."""

    bind: Parameter[int] | Parameter[float]


@dataclass(frozen=True, eq=False)
class Toggle(Control):
    """Render a boolean switch."""

    bind: Parameter[bool]


@dataclass(frozen=True, eq=False)
class Select(Control):
    """Render a choice among declared options."""

    bind: Parameter[str]
    labels: tuple[Text, ...] = ()
    segmented: bool = False


@dataclass(frozen=True, eq=False)
class RectSelector:
    """Edit a rectangular region in the preview."""

    view: Preview
    bind: Parameter[Rect | None]
    crop_output: Output | None = None


@dataclass(frozen=True, eq=False)
class PointsSelector:
    """Select sampling positions in a preview."""

    view: Preview
    bind: Parameter[Points | None]


@dataclass(frozen=True, eq=False)
class RegionsSelector:
    """Edit multiple regions in source coordinates."""

    view: Preview
    bind: Parameter[Regions | None]
    grid: Parameter[int] | None = None
    default_size: tuple[int, int] = (32, 32)
    overrides: tuple[tuple[str, Parameter[Any]], ...] = ()
    indicators: tuple[Parameter[str], ...] = ()
    auto_filter: Parameter[bool] | None = None


type Component = Preview | Slider | NumberField | Toggle | Select | RectSelector | PointsSelector | RegionsSelector
