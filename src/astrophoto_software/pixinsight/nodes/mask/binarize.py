"""Separate bright and dark pixels at a threshold."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_binarize_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    threshold_rk_value: Annotated[float, "threshold_rk"],
    threshold_g_value: Annotated[float, "threshold_g"],
    threshold_b_value: Annotated[float, "threshold_b"],
    is_global_enabled: Annotated[bool, "is_global"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind Binarize parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        threshold_rk_value: Red or grayscale.
        threshold_g_value: Green.
        threshold_b_value: Blue.
        is_global_enabled: Link thresholds.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "Binarize",
        is_mask_inverted=is_mask_inverted,
        thresholdRK=threshold_rk_value,
        thresholdG=threshold_g_value,
        thresholdB=threshold_b_value,
        isGlobal=is_global_enabled,
    )


PIXINSIGHT_BINARIZE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightBinarize",
    title={"en": "PixInsight Binarize", "zh": "PixInsight 二值化"},
    category={"en": "Masks", "zh": "蒙版"},
    description={"en": "Separate bright and dark pixels at a threshold.", "zh": "按阈值生成二值图。"},
    search_aliases=["Binarize"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("threshold_rk", "Red or grayscale", "红色或灰度阈值", 0.5, 0, 1, 0.001),
        create_process_control("threshold_g", "Green", "绿色阈值", 0.5, 0, 1, 0.001),
        create_process_control("threshold_b", "Blue", "蓝色阈值", 0.5, 0, 1, 0.001),
        create_process_control("is_global", "Link thresholds", "联动阈值", True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_binarize_node,
)
