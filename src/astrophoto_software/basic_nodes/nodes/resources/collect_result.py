"""Declare the resource node that collects an image result."""

from astrophoto.nodes import HostNodeDefinition, NodeInputPort, NodeParameterDescriptor, NodePreviewComponent, load_localized_node_catalog

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "source", port_display_label=node_locale_catalog.inputs.source
)

COLLECT_RESULT_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoCollectResult",
    node_locale_catalog.title,
    (),
    None,
    node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_parameter_descriptors=(
        NodeParameterDescriptor(
            "catalog",
            node_locale_catalog.parameters.catalog.label,
            "",
            resource_control_kind="image-catalog",
            parameter_summary_text=node_locale_catalog.parameters.catalog.summary,
            parameter_description_text=node_locale_catalog.parameters.catalog.description,
        ),
    ),
    declared_component_descriptors=(NodePreviewComponent(SOURCE_IMAGE_INPUT),),
    resource_action_kind="collect_image",
    is_terminal_node=True,
)
