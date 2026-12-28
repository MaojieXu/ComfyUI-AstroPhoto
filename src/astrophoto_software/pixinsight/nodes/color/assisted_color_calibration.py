"""Adjust RGB balance with native histogram and saturation controls."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_assisted_color_calibration_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    red_correction_factor_value: Annotated[float, "red_correction_factor"],
    green_correction_factor_value: Annotated[float, "green_correction_factor"],
    blue_correction_factor_value: Annotated[float, "blue_correction_factor"],
    histogram_shadows_value: Annotated[float, "histogram_shadows"],
    histogram_highlights_value: Annotated[float, "histogram_highlights"],
    histogram_midtones_value: Annotated[float, "histogram_midtones"],
    saturation_boost_value: Annotated[float, "saturation_boost"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind AssistedColorCalibration parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        red_correction_factor_value: Red factor.
        green_correction_factor_value: Green factor.
        blue_correction_factor_value: Blue factor.
        histogram_shadows_value: Shadows.
        histogram_highlights_value: Highlights.
        histogram_midtones_value: Midtones.
        saturation_boost_value: Saturation.
        is_mask_inverted: Reverse the optional protection mask.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if histogram_shadows_value >= histogram_highlights_value:
        raise ValueError("Invalid AssistedColorCalibration range: check HistogramShadows, HistogramHighlights")
    pixinsight_frame_adapter.run_view_process(
        "AssistedColorCalibration",
        is_mask_inverted=is_mask_inverted,
        redCorrectionFactor=red_correction_factor_value,
        GreenCorrectionFactor=green_correction_factor_value,
        BlueCorrectionFactor=blue_correction_factor_value,
        HistogramShadows=histogram_shadows_value,
        HistogramHighlights=histogram_highlights_value,
        HistogramMidtones=histogram_midtones_value,
        SaturationBoost=saturation_boost_value,
    )


PIXINSIGHT_ASSISTED_COLOR_CALIBRATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightAssistedColorCalibration",
    title={"en": "PixInsight Assisted Color Calibration", "zh": "PixInsight 辅助颜色校准"},
    category={"en": "Color", "zh": "色彩"},
    description={
        "en": "Adjust RGB balance with native histogram and saturation controls.",
        "zh": "通过各通道增益、直方图和饱和度调节 RGB 色彩平衡。",
    },
    search_aliases=["AssistedColorCalibration"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("red_correction_factor", "Red factor", "红色系数", 1.0, 0, 2, 0.01),
        create_process_control("green_correction_factor", "Green factor", "绿色系数", 1.0, 0, 2, 0.01),
        create_process_control("blue_correction_factor", "Blue factor", "蓝色系数", 1.0, 0, 2, 0.01),
        create_process_control("histogram_shadows", "Shadows", "暗部", 0.0, 0, 1, 0.001),
        create_process_control("histogram_highlights", "Highlights", "亮部", 1.0, 0, 1, 0.001),
        create_process_control("histogram_midtones", "Midtones", "中间调", 0.5, 0, 1, 0.001),
        create_process_control("saturation_boost", "Saturation", "饱和度", 1.0, 0, 2, 0.01, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_assisted_color_calibration_node,
)
