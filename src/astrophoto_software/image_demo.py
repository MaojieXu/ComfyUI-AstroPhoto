"""Isolated two-node catalog. Ordinary installations retain their file nodes."""

import json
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
    ToggleControlComponent,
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


def _create_stretch_image_node(image_backend_callback) -> HostNodeDefinition:
    """Bind the isolated image bridge to the current IMAGE runtime and localized help.

    Args:
        image_backend_callback: Callable executing one native IMAGE stretch request.

    Returns:
        Node definition configured with localized help and live image backend.
    """
    locale_root_path = Path(__file__).parent / "siril/i18n"
    localized_json_documents = [
        json.loads(
            (locale_root_path / locale_language_code / "stretch/auto_stretch.json").read_text(
                encoding="utf8"
            )
        )
        for locale_language_code in ("en", "zh-CN")
    ]

    def read_localized_text(*localization_key_path: str) -> LocalizedTextValue:
        """Read localized text from both language documents.

        Args:
            *localization_key_path: Nested JSON object keys selecting one localized value.

        Returns:
            English and Chinese text selected by the same key path.
        """
        localized_text_values = []
        for localized_document_value in localized_json_documents:
            for localization_path_key in localization_key_path:
                localized_document_value = localized_document_value[
                    localization_path_key
                ]
            localized_text_values.append(localized_document_value)
        return LocalizedTextValue(*localized_text_values)

    def load_parameter_help(
        node_parameter_identifier: str,
    ) -> dict[str, LocalizedTextValue]:
        """Load localized help fields for one parameter identifier.

        Args:
            node_parameter_identifier: Parameter key inside the software help document.

        Returns:
            Mapping of label and description fields to localized text.
        """
        return {
            parameter_descriptor_field_name: read_localized_text(
                "parameters", node_parameter_identifier, help_field_name
            )
            for help_field_name, parameter_descriptor_field_name in (
                ("label", "parameter_display_label"),
                ("description", "parameter_description_text"),
            )
        }

    siril_node_ports = (
        NodeInputPort.create_image_input(
            "image", port_display_label=read_localized_text("inputs", "image")
        ),
        NodeOutputPort.create_image_output(
            "result",
            port_display_label=read_localized_text("outputs", "result"),
            declared_display_range=(0.0, 1.0),
        ),
    )
    siril_node_parameters = (
        NodeParameterDescriptor.create_float_parameter(
            "shadowsclip",
            default_parameter_value=-2.8,
            minimum_allowed_value=-10.0,
            maximum_allowed_value=10.0,
            parameter_step_increment=0.1,
            **load_parameter_help("shadowsclip"),
        ),
        NodeParameterDescriptor.create_float_parameter(
            "targetbg",
            default_parameter_value=0.25,
            minimum_allowed_value=0.0,
            maximum_allowed_value=1.0,
            parameter_step_increment=0.01,
            **load_parameter_help("targetbg"),
        ),
        NodeParameterDescriptor.create_boolean_parameter(
            "linked",
            is_default_parameter_value=True,
            **load_parameter_help("linked"),
        ),
    )
    return HostNodeDefinition(
        node_type_identifier="AstroPhotoSirilImageAutoStretch",
        display_title_text=read_localized_text("title"),
        display_description_text=read_localized_text("description"),
        category_label_text=read_localized_text("category"),
        declared_input_ports=(siril_node_ports[0],),
        declared_output_ports=(siril_node_ports[1],),
        declared_parameter_descriptors=siril_node_parameters,
        declared_component_descriptors=(
            SliderControlComponent(siril_node_parameters[0]),
            SliderControlComponent(siril_node_parameters[1]),
            ToggleControlComponent(siril_node_parameters[2]),
            NodePreviewComponent(
                siril_node_ports[0],
                siril_node_ports[1],
                default_preview_port=siril_node_ports[1],
                is_linear_display_enabled=True,
            ),
        ),
        execution_backend_callback=None,
        image_backend_callback=image_backend_callback,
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
        siril_image_exchange_adapter,
    )

    shadows_clipping_value = parameter_values_by_identifier.pop("shadowsclip")
    target_background_value = parameter_values_by_identifier.pop("targetbg")
    is_linked_channels = parameter_values_by_identifier.pop("linked")
    operation_cancellation_callback = parameter_values_by_identifier.pop(
        "cancel"
    )
    input_source_generation_key = parameter_values_by_identifier.pop(
        "source_key", None
    )
    operation_timeout_seconds = parameter_values_by_identifier.pop(
        "operation_timeout_seconds", 60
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
        shadows_clipping_value=shadows_clipping_value,
        target_background_value=target_background_value,
        is_linked_channels=is_linked_channels,
        operation_cancellation_callback=operation_cancellation_callback,
        input_source_generation_key=input_source_generation_key,
        operation_timeout_seconds=operation_timeout_seconds,
    )


def load_image_bundles():
    """Load the experiment only when selected by the local development host."""
    from astrophoto_software.siril.adapter.image_bridge import siril_image_exchange_adapter
    from astrophoto_software.siril.bundle import SIRIL_SOFTWARE_BUNDLE

    return replace(
        CORE_RESOURCE_BUNDLE,
        declared_node_definitions=(ISOLATED_SOURCE_NODE_DEFINITION,),
    ), replace(
        SIRIL_SOFTWARE_BUNDLE,
        declared_node_definitions=(
            _create_stretch_image_node(run_image_demo_autostretch),
        ),
        external_program_definition=replace(
            SIRIL_SOFTWARE_BUNDLE.external_program_definition,
            program_shutdown_callback=siril_image_exchange_adapter.close_image_exchange_worker,
        ),
    )
