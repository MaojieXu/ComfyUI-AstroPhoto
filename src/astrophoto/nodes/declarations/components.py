"""Describe node controls and their preview coordinate sources."""

from dataclasses import dataclass
from typing import Any

from .locales import LocalizedTextValue
from .parameters import NodeParameterDescriptor, RectangleGeometryValue, SamplingPointValues, SamplingRegionValues
from .ports import NodeInputPort, NodeOutputPort


@dataclass(frozen=True, eq=False, init=False)
class NodePreviewComponent:
    """Expose previewable ports and the initial display mode."""

    preview_source_ports: tuple[NodeInputPort[Any] | NodeOutputPort, ...]
    default_preview_port: NodeInputPort[Any] | NodeOutputPort
    is_linear_display_enabled: bool

    def __init__(
        self,
        *preview_source_ports: NodeInputPort[Any] | NodeOutputPort,
        default_preview_port: NodeInputPort[Any] | NodeOutputPort | None = None,
        is_linear_display_enabled: bool = False,
    ) -> None:
        """Select a default preview source from the supplied ports.

        Args:
            preview_source_ports: Previewable input and output ports in display order.
            default_preview_port: Initial preview port, or the first source when omitted.
            is_linear_display_enabled: Whether the viewer should avoid nonlinear display stretching.
        """
        if (
            not preview_source_ports
            or len(set(preview_source_ports)) != len(preview_source_ports)
            or (default_preview_port is not None and default_preview_port not in preview_source_ports)
        ):
            raise ValueError("Invalid preview sources")
        object.__setattr__(self, "preview_source_ports", preview_source_ports)
        object.__setattr__(
            self,
            "default_preview_port",
            preview_source_ports[0] if default_preview_port is None else default_preview_port,
        )
        object.__setattr__(self, "is_linear_display_enabled", is_linear_display_enabled)


@dataclass(frozen=True, eq=False, kw_only=True)
class NodeControlComponent:
    """Associate a node control with its parameter."""

    is_advanced_control: bool = False
    control_group_label: LocalizedTextValue | None = None
    control_visibility_condition: (
        tuple[NodeParameterDescriptor[str], tuple[str, ...]]
        | tuple[NodeParameterDescriptor[bool], tuple[bool, ...]]
        | None
    ) = None


@dataclass(frozen=True, eq=False)
class SliderControlComponent(NodeControlComponent):
    """Render a stepped numeric control."""

    bound_parameter_descriptor: NodeParameterDescriptor[int] | NodeParameterDescriptor[float]


@dataclass(frozen=True, eq=False)
class NumberFieldControlComponent(NodeControlComponent):
    """Request direct numeric entry for a parameter."""

    bound_parameter_descriptor: NodeParameterDescriptor[int] | NodeParameterDescriptor[float]


@dataclass(frozen=True, eq=False)
class ToggleControlComponent(NodeControlComponent):
    """Render a boolean switch."""

    bound_parameter_descriptor: NodeParameterDescriptor[bool]


@dataclass(frozen=True, eq=False)
class ChoiceSelectControl(NodeControlComponent):
    """Render a choice among declared options."""

    bound_parameter_descriptor: NodeParameterDescriptor[str]
    option_display_labels: tuple[LocalizedTextValue, ...] = ()
    is_segmented_selection: bool = False


@dataclass(frozen=True, eq=False)
class RectangleSelectorControl:
    """Edit a rectangular region in the preview."""

    target_preview_component: NodePreviewComponent
    bound_parameter_descriptor: NodeParameterDescriptor[RectangleGeometryValue | None]
    crop_output_port: NodeOutputPort | None = None


@dataclass(frozen=True, eq=False)
class PointSelectorControl:
    """Select sampling positions in a preview."""

    target_preview_component: NodePreviewComponent
    bound_parameter_descriptor: NodeParameterDescriptor[SamplingPointValues | None]


@dataclass(frozen=True, eq=False)
class RegionGroupSelectorControl:
    """Edit multiple regions in source coordinates."""

    target_preview_component: NodePreviewComponent
    bound_parameter_descriptor: NodeParameterDescriptor[SamplingRegionValues | None]
    grid_parameter_descriptor: NodeParameterDescriptor[int] | None = None
    default_region_size: tuple[int, int] = (32, 32)
    parameter_override_records: tuple[tuple[str, NodeParameterDescriptor[Any]], ...] = ()
    indicator_parameter_descriptors: tuple[NodeParameterDescriptor[str], ...] = ()
    automatic_filter_parameter: NodeParameterDescriptor[bool] | None = None


type NodeComponentDescriptor = (
    NodePreviewComponent
    | SliderControlComponent
    | NumberFieldControlComponent
    | ToggleControlComponent
    | ChoiceSelectControl
    | RectangleSelectorControl
    | PointSelectorControl
    | RegionGroupSelectorControl
)
