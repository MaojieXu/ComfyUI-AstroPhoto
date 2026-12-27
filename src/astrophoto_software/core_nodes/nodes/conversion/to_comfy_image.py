"""Convert a cached frame to a ComfyUI tensor."""

from typing import Annotated

import numpy

from astrophoto.nodes import (
    COMFY_IMAGE_TYPE,
    IMAGE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    ResourceNodeContext,
    create_frame_definition,
)


def run_to_comfy_image_node(
    resource_node_context: ResourceNodeContext,
    source_image_reference: Annotated[object, "image"],
) -> numpy.ndarray:
    """Read the unstretched frame for the native image writer.

    Args:
        resource_node_context: Current canvas operations.
        source_image_reference: Cached image to decode.
    """
    return resource_node_context.convert_to_comfy_image(source_image_reference)


TO_COMFY_IMAGE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoToComfyImage",
    title={"en": "To ComfyUI IMAGE", "zh": "转为 ComfyUI IMAGE"},
    category={"en": "Format Conversion", "zh": "格式转换"},
    description={
        "en": "Decode one frame to a float32 RGB tensor without stretching.",
        "zh": "将单帧解码为浮点 RGB 张量，不做拉伸。",
    },
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Image path", "zh": "图像路径"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=COMFY_IMAGE_TYPE,
            port_title_text={"en": "ComfyUI IMAGE", "zh": "ComfyUI IMAGE"},
        ),
    },
    parameters=(),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_to_comfy_image_node,
    resource_action="to_image",
)
