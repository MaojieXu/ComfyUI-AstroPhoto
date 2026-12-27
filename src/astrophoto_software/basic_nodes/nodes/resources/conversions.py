"""Explicit conversion between a cached frame and a ComfyUI tensor."""

from astrophoto.nodes import HostNodeDefinition, LocalizedTextValue, NodeInputPort, NodeOutputPort, NodePreviewComponent

FRAME_PATH_LABEL = LocalizedTextValue("Image path", "图像路径")
NATIVE_IMAGE_LABEL = LocalizedTextValue("ComfyUI IMAGE", "ComfyUI IMAGE")
NATIVE_IMAGE_OUTPUT = NodeOutputPort.create_image_output("image", port_display_label=NATIVE_IMAGE_LABEL)
FRAME_PATH_OUTPUT = NodeOutputPort.create_image_output("image", port_display_label=FRAME_PATH_LABEL)

TO_COMFY_IMAGE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoToComfyImage",
    LocalizedTextValue("To ComfyUI IMAGE", "转为 ComfyUI IMAGE"),
    (NATIVE_IMAGE_OUTPUT,),
    None,
    LocalizedTextValue("Decode one frame to a float32 RGB tensor without stretching.", "将单帧解码为浮点 RGB 张量，不做拉伸。"),
    declared_input_ports=(NodeInputPort.create_image_input("image", port_display_label=FRAME_PATH_LABEL),),
    declared_component_descriptors=(NodePreviewComponent(NATIVE_IMAGE_OUTPUT),),
    resource_action_kind="to_image",
)

FROM_COMFY_IMAGE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoFromComfyImage",
    LocalizedTextValue("To AstroPhoto Image", "转为 AstroPhoto 图像"),
    (FRAME_PATH_OUTPUT,),
    None,
    LocalizedTextValue("Cache one grayscale or RGB tensor as an AstroPhoto frame.", "将单张灰度或 RGB 图像写入画布缓存。"),
    declared_input_ports=(NodeInputPort.create_image_input("image", port_display_label=NATIVE_IMAGE_LABEL),),
    declared_component_descriptors=(NodePreviewComponent(FRAME_PATH_OUTPUT),),
    resource_action_kind="from_image",
)
