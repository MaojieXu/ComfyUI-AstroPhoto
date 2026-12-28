"""Adapt contrast to differences between neighboring pixels."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_adaptive_stretch_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    noise_threshold_value: Annotated[float, "noise_threshold"],
    is_use_protection_enabled: Annotated[bool, "use_protection"],
    contrast_protection_value: Annotated[float, "protection"],
    max_curve_points_value: Annotated[int, "max_curve_points"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind AdaptiveStretch parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        noise_threshold_value: Noise threshold.
        is_use_protection_enabled: Enable protection.
        contrast_protection_value: Protection.
        max_curve_points_value: Maximum curve points.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "AdaptiveStretch",
        is_mask_inverted=is_mask_inverted,
        noiseThreshold=noise_threshold_value,
        useProtection=is_use_protection_enabled,
        protection=contrast_protection_value,
        maxCurvePoints=max_curve_points_value,
    )


PIXINSIGHT_ADAPTIVE_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightAdaptiveStretch",
    title={"en": "PixInsight Adaptive Stretch", "zh": "PixInsight 自适应拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Adapt contrast to differences between neighboring pixels.", "zh": "根据相邻像素的差异调整局部明暗。"},
    search_aliases=["AdaptiveStretch"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("noise_threshold", "Noise threshold", "噪声阈值", 0.001, 0, 1, 0.0001),
        create_process_control("use_protection", "Enable protection", "启用保护", False),
        create_process_control("protection", "Protection", "保护强度", 0.01, 0, 1, 0.001),
        create_process_control("max_curve_points", "Maximum curve points", "曲线最大点数", 1000000, 32, 1000000, 1),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_adaptive_stretch_node,
)
