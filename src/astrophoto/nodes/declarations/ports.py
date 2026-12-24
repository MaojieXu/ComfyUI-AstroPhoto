"""Describe image and sequence ports and their display ranges."""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal

from .locales import Text

type DisplayRangeValue = tuple[float, float]
type DisplayRange = DisplayRangeValue | Callable[[Any], DisplayRangeValue | None]


@dataclass(frozen=True, eq=False)
class Input[T]:
    """Declare a typed argument supplied by an upstream node."""

    id: str
    kind: Literal["image", "sequence", "folder"]
    label: Text
    prefix: str | None = None
    optional: bool = False

    @staticmethod
    def image(id: str, *, label: Text) -> "Input[Path]":
        """Declare a required working image."""
        return Input(id, "image", label)

    @staticmethod
    def optional_image(id: str, *, label: Text) -> "Input[Path | None]":
        """Allow the image port to remain disconnected."""
        return Input(id, "image", label, optional=True)

    @staticmethod
    def sequence(id: str, *, label: Text) -> "Input[tuple[Path, ...]]":
        """Declare an ordered sequence of working images."""
        return Input(id, "sequence", label)


@dataclass(frozen=True, eq=False)
class Output:
    """Declare a named result and its optional display policy."""

    id: str
    label: Text
    kind: Literal["image", "sequence", "folder"] = "image"

    members: int = 1
    display_range: DisplayRange | None = None

    def __post_init__(self) -> None:
        """Validate static display bounds before execution."""
        if self.display_range is not None and not callable(self.display_range):
            validate_display_range(self.display_range, self.id)

    @classmethod
    def sequence(cls, id: str, *, label: Text, members: int, display_range: DisplayRange | None = None) -> "Output":
        """Declare an ordered result with a fixed member count."""
        if members < 1:
            raise ValueError(id)
        return cls(id, label, "sequence", members, display_range)

    @classmethod
    def image(cls, id: str, *, label: Text, display_range: DisplayRange | None = None) -> "Output":
        """Declare one image result."""
        return cls(id, label, display_range=display_range)


def validate_display_range(value: DisplayRangeValue, port: str) -> DisplayRangeValue:
    """Reject invalid display bounds for the named port."""
    low, high = value
    if not (isfinite(low) and isfinite(high) and low < high):
        raise ValueError(f"Invalid display range for {port}")
    return value


def resolve_display_range(value: DisplayRange | None, context: Any) -> DisplayRangeValue | None:
    """Resolve static or context-dependent display bounds."""
    bounds = value(context) if callable(value) else value
    return validate_display_range(bounds, "output") if bounds is not None else None
