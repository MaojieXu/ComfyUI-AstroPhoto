"""Detect and replace hot and cold pixels."""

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

COLD_PIXEL_SIGMA_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="cold",
    title={"en": "Cold sigma", "zh": "冷像素阈值"},
    description={"en": "Lower the threshold to detect more cold pixels.", "zh": "降低阈值会检测更多暗点。"},
    default=3.0,
    min=0.1,
    max=20,
    step=0.1,
)

HOT_PIXEL_SIGMA_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="hot",
    title={"en": "Hot sigma", "zh": "热像素阈值"},
    description={"en": "Lower the threshold to detect more hot pixels.", "zh": "降低阈值会检测更多亮点。"},
    default=3.0,
    min=0.1,
    max=20,
    step=0.1,
)

IS_BAYER_INPUT_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="cfa",
    title={"en": "Bayer image", "zh": "拜耳图像"},
    description={"en": "Enable for undemosaiced Bayer data only.", "zh": "未去马赛克的图像启用。"},
    default=False,
)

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


def run_siril_bad_pixel_correction_node(
    siril_frame_adapter: SirilFrameAdapter,
    cold_pixel_sigma: Annotated[float, "cold"],
    hot_pixel_sigma: Annotated[float, "hot"],
    is_bayer_input: Annotated[bool, "cfa"],
    bayer_pattern_name: Annotated[str, "pattern"],
) -> None:
    """Build the Siril commands for automatic cosmetic correction.

    Args:
        siril_frame_adapter: Commands for the current operation.
        cold_pixel_sigma: Cold sigma.
        hot_pixel_sigma: Hot sigma.
        is_bayer_input: Bayer image.
        bayer_pattern_name: Bayer pattern.
    """
    if is_bayer_input:
        siril_frame_adapter.set_bayer_pattern(bayer_pattern_name)
    siril_frame_adapter.run_frame_command("find_cosme_cfa" if is_bayer_input else "find_cosme", cold_pixel_sigma, hot_pixel_sigma)


SIRIL_BAD_PIXEL_CORRECTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilBadPixelCorrection",
    title={"en": "Siril Automatic Cosmetic Correction", "zh": "Siril 自动坏点校正"},
    category={"en": "Calibration", "zh": "图像校准"},
    description={"en": "Detect and replace hot and cold pixels.", "zh": "自动检测并修复过亮和过暗的坏点。"},
    search_aliases=["find_cosme", "find_cosme_cfa"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Automatic Cosmetic Correction source (Input Image).", "zh": "自动坏点校正的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={
                "en": "Automatic Cosmetic Correction result (Output Image).",
                "zh": "自动坏点校正的输出图像。",
            },
        ),
    },
    parameters=(
        COLD_PIXEL_SIGMA_PARAMETER,
        HOT_PIXEL_SIGMA_PARAMETER,
        IS_BAYER_INPUT_PARAMETER,
        BAYER_PATTERN_NAME_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_bad_pixel_correction_node,
)
