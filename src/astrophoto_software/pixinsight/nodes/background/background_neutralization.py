"""Neutralize sky color in a linear RGB image."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_background_neutralization_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    background_low_value: Annotated[float, "background_low"],
    background_high_value: Annotated[float, "background_high"],
    neutralization_mode_name: Annotated[str, "mode"],
    target_background_value: Annotated[float, "target_background"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind BackgroundNeutralization parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        background_low_value: Lower limit.
        background_high_value: Upper limit.
        neutralization_mode_name: Mode.
        target_background_value: Target.
        is_mask_inverted: Reverse the optional protection mask.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if background_low_value >= background_high_value:
        raise ValueError("Invalid BackgroundNeutralization range: check backgroundLow, backgroundHigh")
    pixinsight_frame_adapter.run_view_process(
        "BackgroundNeutralization",
        is_mask_inverted=is_mask_inverted,
        backgroundLow=background_low_value,
        backgroundHigh=background_high_value,
        mode={"TargetBackground": 0, "Rescale": 1, "RescaleAsNeeded": 2, "Truncate": 3}[neutralization_mode_name],
        targetBackground=target_background_value,
    )


PIXINSIGHT_BACKGROUND_NEUTRALIZATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightBackgroundNeutralization",
    title={"en": "PixInsight Background Neutralization", "zh": "PixInsight 背景中和"},
    category={"en": "Background", "zh": "背景校正"},
    description={"en": "Neutralize sky color in a linear RGB image.", "zh": "中和线性 RGB 图像的天空背景偏色。"},
    search_aliases=["BackgroundNeutralization"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("background_low", "Lower limit", "采样下限", 0.0, 0, 1, 0.0001),
        create_process_control("background_high", "Upper limit", "采样上限", 0.1, 0, 1, 0.0001),
        create_process_control(
            "mode",
            "Mode",
            "处理方式",
            "RescaleAsNeeded",
            choice_option_values=("TargetBackground", "Rescale", "RescaleAsNeeded", "Truncate"),
        ),
        create_process_control("target_background", "Target", "目标背景", 0.001, 0, 1, 0.0001),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_background_neutralization_node,
)
