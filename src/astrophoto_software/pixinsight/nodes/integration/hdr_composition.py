"""Combine aligned exposures of the same field."""

from typing import Annotated

from astrophoto.nodes import SEQUENCE_PATH_TYPE, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_hdr_composition_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    mask_binarizing_threshold_value: Annotated[float, "mask_binarizing_threshold"],
    mask_smoothness_value: Annotated[int, "mask_smoothness"],
    mask_growth_value: Annotated[int, "mask_growth"],
    replace_large_scales_value: Annotated[int, "replace_large_scales"],
    is_auto_exposures_enabled: Annotated[bool, "auto_exposures"],
    is_reject_black_enabled: Annotated[bool, "reject_black"],
) -> None:
    """Bind HDRComposition parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        mask_binarizing_threshold_value: Mask threshold.
        mask_smoothness_value: Mask smoothness.
        mask_growth_value: Mask growth.
        replace_large_scales_value: Replace large scales.
        is_auto_exposures_enabled: Order exposures automatically.
        is_reject_black_enabled: Reject black.
    """
    pixinsight_frame_adapter.run_global_process(
        "HDRComposition",
        maskBinarizingThreshold=mask_binarizing_threshold_value,
        maskSmoothness=mask_smoothness_value,
        maskGrowth=mask_growth_value,
        replaceLargeScales=replace_large_scales_value,
        autoExposures=is_auto_exposures_enabled,
        rejectBlack=is_reject_black_enabled,
        outputMasks=False,
        generate64BitResult=False,
    )


PIXINSIGHT_HDR_COMPOSITION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightHDRComposition",
    title={"en": "PixInsight HDR Composition", "zh": "PixInsight HDR 合成"},
    category={"en": "Integration", "zh": "叠加与归一化"},
    description={"en": "Combine aligned exposures of the same field.", "zh": "合成同一视场中至少两张已配准的不同曝光图像。"},
    search_aliases=["HDRComposition"],
    inputs={"sequence": FrameInputDefinition(SEQUENCE_PATH_TYPE, {"en": "Sequence path", "zh": "序列路径"})},
    trial_policy="disabled",
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("mask_binarizing_threshold", "Mask threshold", "蒙版阈值", 0.8, 0, 1, 0.01),
        create_process_control("mask_smoothness", "Mask smoothness", "蒙版平滑", 7, 0, 100, 1),
        create_process_control("mask_growth", "Mask growth", "蒙版扩张", 1, 0, 25, 1),
        create_process_control("replace_large_scales", "Replace large scales", "替换大尺度", 0, 0, 10, 1),
        create_process_control("auto_exposures", "Order exposures automatically", "自动排列曝光", True),
        create_process_control("reject_black", "Reject black", "排除黑色像素", True),
    ),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_hdr_composition_node,
)
