"""Adjust color strength while protecting the background."""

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

SATURATION_ADJUSTMENT_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="amount",
    title={"en": "Amount", "zh": "调整量"},
    description={"en": "Positive values boost saturation and negative values reduce it.", "zh": "正值增强，负值减弱。"},
    default=0.2,
    min=-1,
    max=3,
    step=0.01,
)

BACKGROUND_THRESHOLD_FACTOR_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="background",
    title={"en": "Background factor", "zh": "背景保护"},
    description={"en": "Set to zero to disable background protection.", "zh": "设为零时关闭背景保护。"},
    default=1.0,
    min=0,
    max=10,
    step=0.1,
)

HUE_RANGE_INDEX_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="hue",
    title={"en": "Hue range", "zh": "色相范围"},
    description={"en": "Select a hue band from 0 to 5 or 6 for all hues.", "zh": "0 到 5 分别选择不同色段，6 处理全部。"},
    default=6,
    min=0,
    max=6,
    step=1,
)


def run_siril_saturation_node(
    siril_frame_adapter: SirilFrameAdapter,
    saturation_adjustment_value: Annotated[float, "amount"],
    background_threshold_factor: Annotated[float, "background"],
    hue_range_index: Annotated[int, "hue"],
) -> None:
    """Build the Siril commands for color saturation.

    Args:
        siril_frame_adapter: Commands for the current operation.
        saturation_adjustment_value: Amount.
        background_threshold_factor: Background factor.
        hue_range_index: Hue range.
    """
    siril_frame_adapter.run_frame_command("satu", saturation_adjustment_value, background_threshold_factor, hue_range_index)


SIRIL_SATURATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilSaturation",
    title={"en": "Siril Color Saturation", "zh": "Siril 色彩饱和度"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Adjust color strength while protecting the background.", "zh": "调节色彩浓度，同时抑制背景色噪。"},
    search_aliases=["satu"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Color Saturation source (Input Image).", "zh": "色彩饱和度的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Color Saturation result (Output Image).", "zh": "色彩饱和度的输出图像。"},
        ),
    },
    parameters=(
        SATURATION_ADJUSTMENT_VALUE_PARAMETER,
        BACKGROUND_THRESHOLD_FACTOR_PARAMETER,
        HUE_RANGE_INDEX_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_saturation_node,
)
