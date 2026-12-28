"""Remove horizontal or vertical sensor banding."""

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

BANDING_CORRECTION_AMOUNT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="amount",
    title={"en": "Strength", "zh": "修正量"},
    description={"en": "Start at one for normal correction.", "zh": "通常从 1 开始。"},
    default=1.0,
    min=0,
    max=4,
    step=0.01,
)

HIGHLIGHT_PROTECTION_SIGMA_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="sigma",
    title={"en": "Highlight protection", "zh": "高光保护"},
    description={"en": "Zero disables highlight protection. Higher values weaken it.", "zh": "设为零关闭，高值减弱保护。"},
    default=1.0,
    min=0,
    max=5,
    step=0.1,
)

IS_VERTICAL_BANDING_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="vertical",
    title={"en": "Vertical bands", "zh": "垂直条纹"},
    description={"en": "Turn off to correct horizontal bands.", "zh": "关闭时处理水平条纹。"},
    default=False,
)


def run_siril_banding_correction_node(
    siril_frame_adapter: SirilFrameAdapter,
    banding_correction_amount: Annotated[float, "amount"],
    highlight_protection_sigma: Annotated[float, "sigma"],
    is_vertical_banding: Annotated[bool, "vertical"],
) -> None:
    """Build the Siril commands for banding correction.

    Args:
        siril_frame_adapter: Commands for the current operation.
        banding_correction_amount: Strength.
        highlight_protection_sigma: Highlight protection.
        is_vertical_banding: Vertical bands.
    """
    siril_frame_adapter.run_frame_command(
        "fixbanding", banding_correction_amount, highlight_protection_sigma, "-vertical" if is_vertical_banding else None
    )


SIRIL_BANDING_CORRECTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilBandingCorrection",
    title={"en": "Siril Banding Correction", "zh": "Siril 条纹修复"},
    category={"en": "Detail", "zh": "降噪与细节"},
    description={"en": "Remove horizontal or vertical sensor banding.", "zh": "校正传感器产生的水平或垂直条纹。"},
    search_aliases=["fixbanding"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Banding Correction source (Input Image).", "zh": "条纹修复的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Banding Correction result (Output Image).", "zh": "条纹修复的输出图像。"},
        ),
    },
    parameters=(
        BANDING_CORRECTION_AMOUNT_PARAMETER,
        HIGHLIGHT_PROTECTION_SIGMA_PARAMETER,
        IS_VERTICAL_BANDING_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_banding_correction_node,
)
