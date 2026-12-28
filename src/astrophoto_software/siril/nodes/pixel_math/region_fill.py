"""Fill a rectangle or a symmetric pair in the Fourier domain."""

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

FILL_PIXEL_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="value",
    title={"en": "Level (ADU)", "zh": "填充值（ADU）"},
    description={"en": "Overwrite the selected region with this level.", "zh": "该区域的像素会被覆盖。"},
    default=0.0,
)

IS_SYMMETRIC_FILL_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="symmetric",
    title={"en": "Symmetric", "zh": "对称填充"},
    description={"en": "Also fill the symmetric region in the Fourier domain.", "zh": "仅在频域操作时启用。"},
    default=False,
)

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


def run_siril_region_fill_node(
    siril_frame_adapter: SirilFrameAdapter,
    fill_pixel_value: Annotated[float, "value"],
    is_symmetric_fill: Annotated[bool, "symmetric"],
    region_left_pixels: Annotated[int, "x"],
    region_top_pixels: Annotated[int, "y"],
    region_width_pixels: Annotated[int, "width"],
    region_height_pixels: Annotated[int, "height"],
) -> None:
    """Build the Siril commands for region fill.

    Args:
        siril_frame_adapter: Commands for the current operation.
        fill_pixel_value: Level (ADU).
        is_symmetric_fill: Symmetric.
        region_left_pixels: Left.
        region_top_pixels: Top.
        region_width_pixels: Width.
        region_height_pixels: Height.
    """
    siril_frame_adapter.run_frame_command(
        "ffill" if is_symmetric_fill else "fill",
        fill_pixel_value,
        region_left_pixels,
        region_top_pixels,
        region_width_pixels,
        region_height_pixels,
    )


SIRIL_REGION_FILL_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilRegionFill",
    title={"en": "Siril Region Fill", "zh": "Siril 区域填充"},
    category={"en": "Pixel Math", "zh": "像素数学"},
    description={"en": "Fill a rectangle or a symmetric pair in the Fourier domain.", "zh": "填充矩形，频域图可对称填充。"},
    search_aliases=["fill", "ffill"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Region Fill source (Input Image).", "zh": "区域填充的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Region Fill result (Output Image).", "zh": "区域填充的输出图像。"},
        ),
    },
    parameters=(
        FILL_PIXEL_VALUE_PARAMETER,
        IS_SYMMETRIC_FILL_PARAMETER,
        REGION_LEFT_PIXELS_PARAMETER,
        REGION_TOP_PIXELS_PARAMETER,
        REGION_WIDTH_PIXELS_PARAMETER,
        REGION_HEIGHT_PIXELS_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_region_fill_node,
)
