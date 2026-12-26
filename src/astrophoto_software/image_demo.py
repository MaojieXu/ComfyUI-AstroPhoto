"""Isolated two-node catalog. Ordinary installations retain their file nodes."""

from dataclasses import replace
from pathlib import Path

import numpy

from astrophoto.nodes import (
    HostNodeDefinition,
    LocalizedTextValue,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    SliderControlComponent,
    SoftwareBundleDefinition,
    ToggleControlComponent,
    load_localized_node_catalog,
)

from .basic_nodes.nodes.resources.bundle import CORE_RESOURCE_BUNDLE
from .basic_nodes.nodes.resources.file_source import FILE_SOURCE_NODE_DEFINITION

ISOLATED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "image", port_display_label=LocalizedTextValue("Image", "图像")
)
ISOLATED_SOURCE_NODE_DEFINITION = replace(
    FILE_SOURCE_NODE_DEFINITION,
    node_type_identifier="AstroPhotoImageSource",
    display_title_text=LocalizedTextValue("Image Source", "图像来源"),
    display_description_text=LocalizedTextValue("Load one library image as IMAGE.", "从素材库读取单张原生图像。"),
    declared_parameter_descriptors=(
        replace(
            FILE_SOURCE_NODE_DEFINITION.declared_parameter_descriptors[0],
            resource_control_kind="matrix-source",
        ),
    ),
    resource_action_kind="matrix",
    declared_output_ports=(ISOLATED_IMAGE_OUTPUT,),
    declared_component_descriptors=(NodePreviewComponent(ISOLATED_IMAGE_OUTPUT),),
)


def _create_stretch_image_node() -> HostNodeDefinition:
    """Bind the isolated image bridge to the current IMAGE runtime and localized help.

    Returns:
        Node definition configured with localized help and live image backend.
    """
    # Resolve the template's resources without importing its future node API.
    stretch_node_catalog = load_localized_node_catalog(
        Path(__file__).parent / "siril/nodes/stretch/auto_stretch.py"
    )
    stretch_image_input = NodeInputPort.create_image_input(
        "image", port_display_label=stretch_node_catalog.inputs.image
    )
    stretch_result_output = NodeOutputPort.create_image_output(
        "result",
        port_display_label=stretch_node_catalog.outputs.result,
        declared_display_range=(0.0, 1.0),
    )
    shadows_clip_parameter = NodeParameterDescriptor.create_float_parameter(
        "shadowsclip",
        default_parameter_value=-2.8,
        minimum_allowed_value=-10.0,
        maximum_allowed_value=10.0,
        parameter_step_increment=0.1,
        parameter_display_label=stretch_node_catalog.parameters.shadowsclip.label,
        parameter_description_text=stretch_node_catalog.parameters.shadowsclip.description,
    )
    target_background_parameter = NodeParameterDescriptor.create_float_parameter(
        "targetbg",
        default_parameter_value=0.25,
        minimum_allowed_value=0.0,
        maximum_allowed_value=1.0,
        parameter_step_increment=0.01,
        parameter_display_label=stretch_node_catalog.parameters.targetbg.label,
        parameter_description_text=stretch_node_catalog.parameters.targetbg.description,
    )
    linked_channels_parameter = NodeParameterDescriptor.create_boolean_parameter(
        "linked",
        is_default_parameter_value=True,
        parameter_display_label=stretch_node_catalog.parameters.linked.label,
        parameter_description_text=stretch_node_catalog.parameters.linked.description,
    )
    return HostNodeDefinition(
        node_type_identifier="AstroPhotoSirilImageAutoStretch",
        display_title_text=stretch_node_catalog.title,
        display_description_text=stretch_node_catalog.description,
        category_label_text=stretch_node_catalog.category,
        declared_input_ports=(stretch_image_input,),
        declared_output_ports=(stretch_result_output,),
        declared_parameter_descriptors=(
            shadows_clip_parameter,
            target_background_parameter,
            linked_channels_parameter,
        ),
        declared_component_descriptors=(
            SliderControlComponent(shadows_clip_parameter),
            SliderControlComponent(target_background_parameter),
            ToggleControlComponent(linked_channels_parameter),
            NodePreviewComponent(
                stretch_image_input,
                stretch_result_output,
                default_preview_port=stretch_result_output,
                is_linear_display_enabled=True,
            ),
        ),
        execution_backend_callback=None,
        image_backend_callback=run_image_demo_autostretch,
        is_terminal_node=True,
    )


def run_image_demo_autostretch(
    executable_filesystem_path: Path,
    input_image_pixels: numpy.ndarray,
    **parameter_values_by_identifier: object,
) -> numpy.ndarray:
    """Map identifier-keyed image parameters to the Siril exchange adapter.

    Args:
        executable_filesystem_path: Validated local Siril CLI path supplied by the host.
        input_image_pixels: One-batch BHWC Float32 image pixels supplied by the host.
        **parameter_values_by_identifier: Node parameter values keyed by ID, plus cancel,
            source_key, and optional operation_timeout_seconds transport values.

    Returns:
        Mapped BHWC Float32 pixels returned by the Siril exchange adapter.

    Raises:
        KeyError: A required node parameter or cancellation callback identifier is absent.
        TypeError: An unexpected identifier or invalid transport value is supplied.
    """
    from astrophoto_software.siril.adapter.image_bridge import (
        DEFAULT_IMAGE_EXCHANGE_TIMEOUT_SECONDS,
        siril_image_exchange_adapter,
    )

    shadows_clip_sigma = parameter_values_by_identifier.pop("shadowsclip")
    target_background_level = parameter_values_by_identifier.pop("targetbg")
    is_linked_channels = parameter_values_by_identifier.pop("linked")
    operation_cancellation_callback = parameter_values_by_identifier.pop("cancel")
    input_source_generation_key = parameter_values_by_identifier.pop("source_key", None)
    operation_timeout_seconds = parameter_values_by_identifier.pop(
        "operation_timeout_seconds", DEFAULT_IMAGE_EXCHANGE_TIMEOUT_SECONDS
    )
    if parameter_values_by_identifier:
        unexpected_parameter_names = ", ".join(
            sorted(parameter_values_by_identifier)
        )
        raise TypeError(
            f"Unexpected image demo autostretch parameters: {unexpected_parameter_names}"
        )
    return siril_image_exchange_adapter.run_siril_autostretch_exchange(
        executable_filesystem_path,
        input_image_pixels,
        shadows_clipping_value=shadows_clip_sigma,
        target_background_value=target_background_level,
        is_linked_channels=is_linked_channels,
        operation_cancellation_callback=operation_cancellation_callback,
        input_source_generation_key=input_source_generation_key,
        operation_timeout_seconds=operation_timeout_seconds,
    )


def load_image_bundles() -> tuple[SoftwareBundleDefinition, SoftwareBundleDefinition]:
    """Load the experiment only when selected by the local development host.

    Returns:
        The isolated source and stretch bundles in registration order.
    """
    from astrophoto_software.siril.adapter.image_bridge import siril_image_exchange_adapter
    from astrophoto_software.siril.bundle import SIRIL_SOFTWARE_BUNDLE

    return replace(
        CORE_RESOURCE_BUNDLE,
        declared_node_definitions=(ISOLATED_SOURCE_NODE_DEFINITION,),
    ), replace(
        SIRIL_SOFTWARE_BUNDLE,
        declared_node_definitions=(_create_stretch_image_node(),),
        external_program_definition=replace(
            SIRIL_SOFTWARE_BUNDLE.external_program_definition,
            program_shutdown_callback=siril_image_exchange_adapter.close_image_exchange_worker,
        ),
    )
