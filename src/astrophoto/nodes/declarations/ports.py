"""Describe image and sequence ports and their display ranges."""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal

from .locales import LocalizedTextValue

type DisplayRangeValue = tuple[float, float]
type DisplayRangeDescriptor = DisplayRangeValue | Callable[[Any], DisplayRangeValue | None]


@dataclass(frozen=True, eq=False)
class NodeInputPort[T]:
    """Declare a typed argument supplied by an upstream node."""

    node_port_identifier: str
    port_media_kind: Literal["image", "sequence", "folder", "native_image", "image_or_sequence"]
    port_display_label: LocalizedTextValue
    dynamic_port_prefix: str | None = None
    is_port_optional: bool = False
    port_description_text: LocalizedTextValue | None = None

    @staticmethod
    def create_image_input(declared_port_identifier: str, *, port_display_label: LocalizedTextValue) -> "NodeInputPort[Path]":
        """Declare a required working image."""
        return NodeInputPort(declared_port_identifier, "image", port_display_label)

    @staticmethod
    def create_optional_image_input(
        declared_port_identifier: str,
        *,
        port_display_label: LocalizedTextValue,
    ) -> "NodeInputPort[Path | None]":
        """Allow the image port to remain disconnected."""
        return NodeInputPort(declared_port_identifier, "image", port_display_label, is_port_optional=True)

    @staticmethod
    def create_sequence_input(declared_port_identifier: str, *, port_display_label: LocalizedTextValue) -> "NodeInputPort[tuple[Path, ...]]":
        """Declare an ordered sequence of working images."""
        return NodeInputPort(declared_port_identifier, "sequence", port_display_label)


@dataclass(frozen=True, eq=False)
class NodeOutputPort:
    """Declare a named result and its optional display policy."""

    node_port_identifier: str
    port_display_label: LocalizedTextValue
    port_media_kind: Literal["image", "sequence", "folder", "native_image"] = "image"

    sequence_member_count: int = 1
    declared_display_range: DisplayRangeDescriptor | None = None
    port_description_text: LocalizedTextValue | None = None

    def __post_init__(self) -> None:
        """Validate static display bounds before execution."""
        if self.declared_display_range is not None and not callable(self.declared_display_range):
            validate_display_range(self.declared_display_range, self.node_port_identifier)

    @classmethod
    def create_sequence_output(
        cls,
        declared_port_identifier: str,
        *,
        port_display_label: LocalizedTextValue,
        sequence_member_count: int,
        declared_display_range: DisplayRangeDescriptor | None = None,
    ) -> "NodeOutputPort":
        """Declare an ordered result with a fixed member count.

        Args:
            declared_port_identifier: Stable output port identifier.
            port_display_label: Bilingual port label.
            sequence_member_count: Number of sequence members produced by the node.
            declared_display_range: Optional static or context-dependent display bounds.
        """
        if sequence_member_count < 1:
            raise ValueError(declared_port_identifier)
        return cls(
            declared_port_identifier,
            port_display_label,
            "sequence",
            sequence_member_count,
            declared_display_range,
        )

    @classmethod
    def create_image_output(
        cls,
        declared_port_identifier: str,
        *,
        port_display_label: LocalizedTextValue,
        declared_display_range: DisplayRangeDescriptor | None = None,
    ) -> "NodeOutputPort":
        """Declare one image result."""
        return cls(
            declared_port_identifier,
            port_display_label,
            declared_display_range=declared_display_range,
        )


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
