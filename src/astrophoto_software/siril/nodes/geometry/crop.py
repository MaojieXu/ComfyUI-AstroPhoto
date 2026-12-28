"""Crop the image to a rectangular region in pixels."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter

REGION_LEFT_PIXELS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="x",
    title={"en": "Left", "zh": "左侧起点"},
    description={"en": "Horizontal pixel offset of the selected region.", "zh": "从左侧起算的像素偏移。"},
    default=0,
    min=0,
    step=1,
)

REGION_TOP_PIXELS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="y",
    title={"en": "Top", "zh": "顶部起点"},
    description={"en": "Vertical pixel offset of the selected region.", "zh": "从顶部起算的像素偏移。"},
    default=0,
    min=0,
    step=1,
)

REGION_WIDTH_PIXELS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="width",
    title={"en": "Width", "zh": "宽度"},
    description={"en": "Width of the selected region in pixels.", "zh": "区域宽度，单位像素。"},
    default=256,
    min=1,
    step=1,
)

REGION_HEIGHT_PIXELS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="height",
    title={"en": "Height", "zh": "高度"},
    description={"en": "Height of the selected region in pixels.", "zh": "区域高度，单位像素。"},
    default=256,
    min=1,
    step=1,
)


def run_siril_crop_node(
    siril_frame_adapter: SirilFrameAdapter,
    region_left_pixels: Annotated[int, "x"],
    region_top_pixels: Annotated[int, "y"],
    region_width_pixels: Annotated[int, "width"],
    region_height_pixels: Annotated[int, "height"],
) -> None:
    """Build the Siril commands for crop.

    Args:
        siril_frame_adapter: Commands for the current operation.
        region_left_pixels: Left.
        region_top_pixels: Top.
        region_width_pixels: Width.
        region_height_pixels: Height.
    """
    siril_frame_adapter.run_frame_command(
        "crop", region_left_pixels, region_top_pixels, region_width_pixels, region_height_pixels
    )


SIRIL_CROP_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilCrop",
    title={"en": "Siril Crop", "zh": "Siril 裁剪"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Crop the image to a rectangular region in pixels.", "zh": "按像素坐标裁剪矩形区域。"},
    search_aliases=["crop"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Crop source (Input Image).", "zh": "裁剪的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Crop result (Output Image).", "zh": "裁剪的输出图像。"},
        ),
    },
    parameters=(
        REGION_LEFT_PIXELS_PARAMETER,
        REGION_TOP_PIXELS_PARAMETER,
        REGION_WIDTH_PIXELS_PARAMETER,
        REGION_HEIGHT_PIXELS_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_crop_node,
)
