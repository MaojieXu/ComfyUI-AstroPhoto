"""Describe image and sequence ports and their display ranges."""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal

from .locales import Text

type DisplayRangeValue = tuple[float, float]
type DisplayRangeDescriptor = DisplayRangeValue | Callable[[Any], DisplayRangeValue | None]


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
    display_range: DisplayRangeDescriptor | None = None

    def __post_init__(self) -> None:
        """Validate static display bounds before execution."""
        if self.display_range is not None and not callable(self.display_range):
            validate_display_range(self.display_range, self.id)

    @classmethod
    def sequence(cls, id: str, *, label: Text, members: int, display_range: DisplayRangeDescriptor | None = None) -> "Output":
        """Declare an ordered result with a fixed member count.

        Args:
            id: Stable output port identifier.
            label: Bilingual port label.
            members: Number of sequence members produced by the node.
            display_range: Optional static or context-dependent display bounds.
        """
        if members < 1:
            raise ValueError(id)
        return cls(id, label, "sequence", members, display_range)

    @classmethod
    def image(cls, id: str, *, label: Text, display_range: DisplayRangeDescriptor | None = None) -> "Output":
        """Declare one image result."""
        return cls(id, label, display_range=display_range)


def validate_display_range(display_range_value: DisplayRangeValue, display_port_identifier: str) -> DisplayRangeValue:
    """Reject invalid display bounds for the named port.

    Args:
        display_range_value: Lower and upper display bounds to validate.
        display_port_identifier: Output port associated with the bounds.
    """
    lower_bound_value, upper_bound_value = display_range_value
    if not (
        isfinite(lower_bound_value)
        and isfinite(upper_bound_value)
        and lower_bound_value < upper_bound_value
    ):
        raise ValueError(f"Invalid display range for {display_port_identifier}")
    return display_range_value


def resolve_display_range(
    declared_display_range: DisplayRangeDescriptor | None,
    node_execution_context: Any,
) -> DisplayRangeValue | None:
    """Resolve static or context-dependent display bounds.

    Args:
        declared_display_range: Static bounds or a callable computing bounds.
        node_execution_context: Current execution context passed to bound callables.
    """
    resolved_display_bounds = (
        declared_display_range(node_execution_context)
        if callable(declared_display_range)
        else declared_display_range
    )
    return validate_display_range(resolved_display_bounds, "output") if resolved_display_bounds is not None else None
