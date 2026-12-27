"""Resolve a library image for use on the canvas."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    FrameOutputDefinition,
    FramePreviewPolicy,
    ImageSourceContext,
    NodeParameterFactory,
    create_frame_definition,
)

IMAGE_SOURCE_PARAMETER = NodeParameterFactory.create_image_source_parameter(
    id="source",
    title={"en": "Image", "zh": "图像"},
    description={
        "en": "Choose a library image or a single sequence frame.",
        "zh": "从素材库选择一张图像或序列中的一帧。",
    },
    default="",
)

def run_image_source_node(image_source_context: ImageSourceContext, source_locator_value: Annotated[str, "source"]) -> object:
    """Resolve the selected image in the current canvas cache.

    Args:
        image_source_context: Source operations bound to the current canvas.
        source_locator_value: Library image or sequence-frame selector.
    """
    return image_source_context.resolve_image_source(source_locator_value)


FILE_SOURCE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoFileSource",
    title={"en": "Image Source", "zh": "图像来源"},
    category={"en": "Assets", "zh": "素材"},
    description={
        "en": "Choose a library image or a single sequence frame.",
        "zh": "从素材库选择一张图像或序列中的一帧。",
    },
    inputs={},
    outputs={
        "file_path": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Image path", "zh": "图像路径"},
        ),
    },
    parameters=(IMAGE_SOURCE_PARAMETER,),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_image_source_node,
    resource_action="file",
)
