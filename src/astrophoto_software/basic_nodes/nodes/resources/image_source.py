"""Expose one library image or sequence frame as a native ComfyUI IMAGE."""

from astrophoto.nodes import HostNodeDefinition, NodeOutputPort, NodePreviewComponent, load_localized_node_catalog

from . import create_resource_parameter

node_locale_catalog = load_localized_node_catalog(__file__)
SOURCE_IMAGE_OUTPUT = NodeOutputPort.create_image_output("image", port_display_label=node_locale_catalog.outputs.image)

IMAGE_SOURCE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoImageSource",
    node_locale_catalog.title,
    (SOURCE_IMAGE_OUTPUT,),
    None,
    node_locale_catalog.description,
    declared_parameter_descriptors=(
        create_resource_parameter("source", node_locale_catalog.parameters.source, resource_control_kind="matrix-source"),
    ),
    declared_component_descriptors=(NodePreviewComponent(SOURCE_IMAGE_OUTPUT),),
    resource_action_kind="matrix",
)
