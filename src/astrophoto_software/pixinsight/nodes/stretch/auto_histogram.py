"""Automatically clip tails and adjust the median."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_auto_histogram_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    is_clip_enabled: Annotated[bool, "clip"],
    is_clip_together_enabled: Annotated[bool, "clip_together"],
    clip_low_r_value: Annotated[float, "clip_low_r"],
    clip_low_g_value: Annotated[float, "clip_low_g"],
    clip_low_b_value: Annotated[float, "clip_low_b"],
    clip_high_r_value: Annotated[float, "clip_high_r"],
    clip_high_g_value: Annotated[float, "clip_high_g"],
    clip_high_b_value: Annotated[float, "clip_high_b"],
    is_stretch_enabled: Annotated[bool, "stretch"],
    is_stretch_together_enabled: Annotated[bool, "stretch_together"],
    stretch_method_value: Annotated[str, "stretch_method"],
    target_median_r_value: Annotated[float, "target_median_r"],
    target_median_g_value: Annotated[float, "target_median_g"],
    target_median_b_value: Annotated[float, "target_median_b"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind AutoHistogram parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        is_clip_enabled: Clip histogram.
        is_clip_together_enabled: Link clipping.
        clip_low_r_value: R Low clip (%).
        clip_low_g_value: G Low clip (%).
        clip_low_b_value: B Low clip (%).
        clip_high_r_value: R High clip (%).
        clip_high_g_value: G High clip (%).
        clip_high_b_value: B High clip (%).
        is_stretch_enabled: Stretch.
        is_stretch_together_enabled: Link stretch.
        stretch_method_value: Stretch method.
        target_median_r_value: R target median.
        target_median_g_value: G target median.
        target_median_b_value: B target median.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "AutoHistogram",
        is_mask_inverted=is_mask_inverted,
        clip=is_clip_enabled,
        clipTogether=is_clip_together_enabled,
        clipLowR=clip_low_r_value,
        clipLowG=clip_low_g_value,
        clipLowB=clip_low_b_value,
        clipHighR=clip_high_r_value,
        clipHighG=clip_high_g_value,
        clipHighB=clip_high_b_value,
        stretch=is_stretch_enabled,
        stretchTogether=is_stretch_together_enabled,
        stretchMethod={"Gamma": 0, "Logarithm": 1, "MTF": 2}[stretch_method_value],
        targetMedianR=target_median_r_value,
        targetMedianG=target_median_g_value,
        targetMedianB=target_median_b_value,
    )


PIXINSIGHT_AUTO_HISTOGRAM_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightAutoHistogram",
    title={"en": "PixInsight Auto Histogram", "zh": "PixInsight 自动直方图"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Automatically clip tails and adjust the median.", "zh": "自动调整直方图截断范围和中位亮度。"},
    search_aliases=["AutoHistogram"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("clip", "Clip histogram", "截断直方图", False),
        create_process_control("clip_together", "Link clipping", "联动截断", True),
        create_process_control("clip_low_r", "R Low clip (%)", "R 暗部截断 (%)", 0.01, 0, 100, 0.001),
        create_process_control("clip_low_g", "G Low clip (%)", "G 暗部截断 (%)", 0.01, 0, 100, 0.001),
        create_process_control("clip_low_b", "B Low clip (%)", "B 暗部截断 (%)", 0.01, 0, 100, 0.001),
        create_process_control("clip_high_r", "R High clip (%)", "R 高光截断 (%)", 0.0, 0, 100, 0.001),
        create_process_control("clip_high_g", "G High clip (%)", "G 高光截断 (%)", 0.0, 0, 100, 0.001, is_advanced_control=True),
        create_process_control("clip_high_b", "B High clip (%)", "B 高光截断 (%)", 0.0, 0, 100, 0.001, is_advanced_control=True),
        create_process_control("stretch", "Stretch", "启用拉伸", True, is_advanced_control=True),
        create_process_control("stretch_together", "Link stretch", "联动拉伸", True, is_advanced_control=True),
        create_process_control(
            "stretch_method",
            "Stretch method",
            "拉伸方法",
            "Gamma",
            choice_option_values=("Gamma", "Logarithm", "MTF"),
            is_advanced_control=True,
        ),
        create_process_control("target_median_r", "R target median", "R 目标中位值", 0.12, 0.001, 0.999, 0.001, is_advanced_control=True),
        create_process_control("target_median_g", "G target median", "G 目标中位值", 0.12, 0.001, 0.999, 0.001, is_advanced_control=True),
        create_process_control("target_median_b", "B target median", "B 目标中位值", 0.12, 0.001, 0.999, 0.001, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_auto_histogram_node,
)
