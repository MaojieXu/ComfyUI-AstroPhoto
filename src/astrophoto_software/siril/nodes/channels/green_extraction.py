"""Extract narrowband signal directly from a Bayer mosaic."""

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

BAYER_PATTERN_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="pattern",
    title={"en": "Bayer pattern", "zh": "拜耳排列"},
    description={
        "en": "Match the actual sensor mosaic before processing.",
        "zh": "按输入图像的实际像素排列选择，裁剪后请重新确认。",
    },
    default="RGGB",
    options=("RGGB", "BGGR", "GRBG", "GBRG"),
)


def run_siril_green_extraction_node(
    siril_frame_adapter: SirilFrameAdapter,
    bayer_pattern_name: Annotated[str, "pattern"],
) -> None:
    """Build the Siril commands for extract green.

    Args:
        siril_frame_adapter: Commands for the current operation.
        bayer_pattern_name: Bayer pattern.
    """
    siril_frame_adapter.set_bayer_pattern(bayer_pattern_name)
    siril_frame_adapter.run_frame_command("extract_Green")


SIRIL_GREEN_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilGreenExtraction",
    title={"en": "Siril Extract Green", "zh": "Siril 提取 绿色通道"},
    category={"en": "Channels", "zh": "通道处理"},
    description={
        "en": "Extract narrowband signal directly from a Bayer mosaic.",
        "zh": "输入未经去马赛克的单通道拜耳图像，按实际排列提取信号。",
    },
    search_aliases=["extract_Green"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Extract Green source (Input Image).", "zh": "提取 绿色通道的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Extract Green result (Output Image).", "zh": "提取 绿色通道的输出图像。"},
        ),
    },
    parameters=(BAYER_PATTERN_NAME_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_green_extraction_node,
)
