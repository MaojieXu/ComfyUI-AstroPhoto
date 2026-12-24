"""Declare typed node controls and validate their ranges and defaults."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal, cast

from .locales import Text
from .ports import Input

type ResourceControl = Literal["matrix-source", "file-source", "folder-source", "member", "members", "image-catalog", "folder-catalog"]
type Rect = tuple[int, int, int, int]
type Points = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Region:
    """Describe a rectangular selection in source pixel coordinates."""

    x: int
    y: int
    width: int
    height: int
    enabled: bool = True
    override: dict[str, str | float] | None = None


type Regions = tuple[Region, ...]


@dataclass(frozen=True, eq=False)
class Parameter[T]:
    """Describe a typed value, its default and its user-facing constraints."""

    id: str
    label: Text
    default: T
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: tuple[str, ...] = ()
    description: Text | None = None
    geometry: Literal["rect", "points", "regions"] | None = None
    relative_to: Input[Any] | None = None
    resource: ResourceControl | None = None

    @staticmethod
    def rect(id: str, *, label: Text, relative_to: Input[Path], description: Text | None = None) -> "Parameter[Rect | None]":
        """Bind a rectangle to the coordinate space of an image input."""
        return Parameter(id, label, None, description=description, geometry="rect", relative_to=relative_to)

    @staticmethod
    def points(id: str, *, label: Text, relative_to: Input[Path], description: Text | None = None) -> "Parameter[Points | None]":
        """Bind sampling points to the coordinates of an image input."""
        return Parameter(id, label, None, description=description, geometry="points", relative_to=relative_to)

    @staticmethod
    def regions(id: str, *, label: Text, relative_to: Input[Path], description: Text | None = None) -> "Parameter[Regions | None]":
        """Bind a set of sampling regions to an image input."""
        return Parameter(id, label, None, description=description, geometry="regions", relative_to=relative_to)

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
        """Declare a bounded integer with an integral step."""
        if type(default) is not int:
            raise ValueError(id)
        return Parameter(id, label, default, min, max, step, description=description)

    @staticmethod
    def boolean(id: str, *, label: Text, default: bool, description: Text | None = None) -> "Parameter[bool]":
        """Declare a two-state control."""
        if type(default) is not bool:
            raise ValueError(id)
        return Parameter(id, label, default, description=description)

    @staticmethod
    def choice(id: str, *, label: Text, default: str, options: tuple[str, ...], description: Text | None = None) -> "Parameter[str]":
        """Declare one choice from a fixed set of options."""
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
        """Declare a continuous control with a suggested editing step."""
        if type(default) not in (int, float):
            raise ValueError(id)
        return Parameter(id, label, float(default), min, max, step, description=description)

    def __post_init__(self) -> None:
        """Check defaults and constraints when the declaration is created."""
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
            self._validate_numeric(cast(float, self.default))

    def _validate_numeric(self, value: float) -> None:
        """Require finite bounds, an in-range default and a positive step."""
        numbers = (self.min, self.max, self.step, value)
        if (
            not all(isfinite(x) for x in numbers if x is not None)
            or (self.min is not None and self.min > value)
            or (self.max is not None and self.max < value)
            or (self.step is not None and self.step <= 0)
        ):
            raise ValueError(self.id)
