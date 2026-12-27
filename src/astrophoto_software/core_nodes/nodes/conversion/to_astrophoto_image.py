"""Convert a ComfyUI tensor to a cached frame."""

from typing import Annotated

from astrophoto.nodes import (
    COMFY_IMAGE_TYPE,
    IMAGE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    ResourceNodeContext,
    create_frame_definition,
)


def run_to_astrophoto_image_node(
    resource_node_context: ResourceNodeContext,
    input_image_tensor: Annotated[object, "image"],
) -> object:
    """Store one native image as a canvas frame.

    Args:
        resource_node_context: Current canvas operations.
        input_image_tensor: Single grayscale or RGB tensor.
    """
    return resource_node_context.cache_image_tensor(input_image_tensor)


FROM_COMFY_IMAGE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoFromComfyImage",
    title={"en": "To AstroPhoto Image", "zh": "转为 AstroPhoto 图像"},
    category={"en": "Format Conversion", "zh": "格式转换"},
    description={
        "en": "Cache one grayscale or RGB tensor as an AstroPhoto frame.",
        "zh": "将单张灰度或 RGB 图像写入画布缓存。",
    },
    inputs={
        "image": FrameInputDefinition(
            port_media_type=COMFY_IMAGE_TYPE,
            port_title_text={"en": "ComfyUI IMAGE", "zh": "ComfyUI IMAGE"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Image path", "zh": "图像路径"},
        ),
    },
    parameters=(),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_to_astrophoto_image_node,
    resource_action="from_image",
)
