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

USE_FULL_RESOLUTION_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="upscale",
    title={"en": "Full resolution", "zh": "恢复原尺寸"},
    description={"en": "Upscale the extracted hydrogen plane to the original size.", "zh": "将提取的 Hα 放大两倍。"},
    default=False,
)


def run_siril_hydrogen_extraction_node(
    siril_frame_adapter: SirilFrameAdapter,
    bayer_pattern_name: Annotated[str, "pattern"],
    use_full_resolution: Annotated[bool, "upscale"],
) -> None:
    """Build the Siril commands for extract hα.

    Args:
        siril_frame_adapter: Commands for the current operation.
        bayer_pattern_name: Bayer pattern.
        use_full_resolution: Full resolution.
    """
    siril_frame_adapter.set_bayer_pattern(bayer_pattern_name)
    siril_frame_adapter.run_frame_command("extract_Ha", "-upscale" if use_full_resolution else None)


SIRIL_HYDROGEN_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilHydrogenExtraction",
    title={"en": "Siril Extract Hα", "zh": "Siril 提取 Hα"},
    category={"en": "Channels", "zh": "通道处理"},
    description={
        "en": "Extract narrowband signal directly from a Bayer mosaic.",
        "zh": "输入未经去马赛克的单通道拜耳图像，按实际排列提取信号。",
    },
    search_aliases=["extract_Ha"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Extract Hα source (Input Image).", "zh": "提取 Hα的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Extract Hα result (Output Image).", "zh": "提取 Hα的输出图像。"},
        ),
    },
    parameters=(
        BAYER_PATTERN_NAME_PARAMETER,
        USE_FULL_RESOLUTION_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_hydrogen_extraction_node,
)
