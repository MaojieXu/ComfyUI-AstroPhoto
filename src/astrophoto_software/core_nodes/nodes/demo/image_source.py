"""Expose one library image or sequence frame as a native ComfyUI IMAGE."""

from astrophoto.nodes import (
    HostNodeDefinition,
    LocalizedTextValue,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
)

SOURCE_IMAGE_OUTPUT = NodeOutputPort.create_image_output("image", port_display_label=LocalizedTextValue("Image", "图像"))

IMAGE_SOURCE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoImageSource",
    LocalizedTextValue("Image Source", "图像来源"),
    (SOURCE_IMAGE_OUTPUT,),
    None,
    LocalizedTextValue(
        "Load one library image or sequence frame as a ComfyUI IMAGE.",
        "将素材库中的单张图像或序列中的一帧读为 ComfyUI IMAGE。",
    ),
    declared_parameter_descriptors=(
        NodeParameterDescriptor(
            "source",
            LocalizedTextValue("Source", "来源"),
            "",
            relative_input_port=None,
            resource_control_kind="matrix-source",
            parameter_summary_text=LocalizedTextValue("Select an image", "选择图像"),
            parameter_description_text=LocalizedTextValue(
                "Choose an image or a frame from a sequence in the asset library.",
                "在素材库中选择单张图像或序列中的一帧。",
            ),
        ),
    ),
    declared_component_descriptors=(NodePreviewComponent(SOURCE_IMAGE_OUTPUT),),
    category_label_text=None,
    resource_action_kind="matrix",
)
