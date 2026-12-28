"""Clamp pixel levels at one or both bounds."""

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

THRESHOLD_LIMIT_MODE_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="mode",
    title={"en": "Mode", "zh": "边界"},
    description={"en": "Clamp both ends or only the selected end.", "zh": "同时限制双边或只限制一边。"},
    default="both",
    options=("both", "low", "high"),
)

LOWER_THRESHOLD_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="low",
    title={"en": "Low", "zh": "下限"},
    description={"en": "Raise lower values to this threshold.", "zh": "低于该值的像素提升到下限。"},
    default=0.0,
)

UPPER_THRESHOLD_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="high",
    title={"en": "High", "zh": "上限"},
    description={"en": "Reduce higher values to this threshold.", "zh": "高于该值的像素降低到上限。"},
    default=65535.0,
)


def run_siril_threshold_clip_node(
    siril_frame_adapter: SirilFrameAdapter,
    threshold_limit_mode: Annotated[str, "mode"],
    lower_threshold_value: Annotated[float, "low"],
    upper_threshold_value: Annotated[float, "high"],
) -> None:
    """Build the Siril commands for threshold clip.

    Args:
        siril_frame_adapter: Commands for the current operation.
        threshold_limit_mode: Mode.
        lower_threshold_value: Low.
        upper_threshold_value: High.
    """
    if threshold_limit_mode == "both" and lower_threshold_value > upper_threshold_value:
        raise ValueError("Inverted thresholds")
    siril_frame_adapter.run_frame_command(
        {"both": "thresh", "low": "threshlo", "high": "threshhi"}[threshold_limit_mode],
        None if threshold_limit_mode == "high" else lower_threshold_value,
        None if threshold_limit_mode == "low" else upper_threshold_value,
    )


SIRIL_THRESHOLD_CLIP_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilThresholdClip",
    title={"en": "Siril Threshold Clip", "zh": "Siril 阈值截断"},
    category={"en": "Pixel Math", "zh": "像素数学"},
    description={"en": "Clamp pixel levels at one or both bounds.", "zh": "限制像素上下界，不生成二值遮罩。"},
    search_aliases=["thresh", "threshlo", "threshhi"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Threshold Clip source (Input Image).", "zh": "阈值截断的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Threshold Clip result (Output Image).", "zh": "阈值截断的输出图像。"},
        ),
    },
    parameters=(
        THRESHOLD_LIMIT_MODE_PARAMETER,
        LOWER_THRESHOLD_VALUE_PARAMETER,
        UPPER_THRESHOLD_VALUE_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_threshold_clip_node,
)
