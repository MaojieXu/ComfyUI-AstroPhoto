"""Add a constant in ADU to every pixel."""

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

PIXEL_OFFSET_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="offset",
    title={"en": "Offset (ADU)", "zh": "偏移量（ADU）"},
    description={"en": "Use a negative offset to lower the background.", "zh": "负值可降低背景。"},
    default=10.0,
)


def run_siril_pixel_offset_node(
    siril_frame_adapter: SirilFrameAdapter,
    pixel_offset_value: Annotated[float, "offset"],
) -> None:
    """Build the Siril commands for pixel offset.

    Args:
        siril_frame_adapter: Commands for the current operation.
        pixel_offset_value: Offset (ADU).
    """
    siril_frame_adapter.run_frame_command("offset", pixel_offset_value)


SIRIL_PIXEL_OFFSET_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilPixelOffset",
    title={"en": "Siril Pixel Offset", "zh": "Siril 像素偏移"},
    category={"en": "Pixel Math", "zh": "像素数学"},
    description={"en": "Add a constant in ADU to every pixel.", "zh": "对每个像素加上固定 ADU 值。"},
    search_aliases=["offset"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Pixel Offset source (Input Image).", "zh": "像素偏移的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Pixel Offset result (Output Image).", "zh": "像素偏移的输出图像。"},
        ),
    },
    parameters=(PIXEL_OFFSET_VALUE_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_pixel_offset_node,
)
