"""Calibrate a linear RGB image against white and background samples."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_color_calibration_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    white_low_value: Annotated[float, "white_low"],
    white_high_value: Annotated[float, "white_high"],
    is_structure_detection_enabled: Annotated[bool, "structure_detection"],
    structure_layers_value: Annotated[int, "structure_layers"],
    noise_layers_value: Annotated[int, "noise_layers"],
    is_manual_white_balance_enabled: Annotated[bool, "manual_white_balance"],
    manual_red_factor_value: Annotated[float, "manual_red_factor"],
    manual_green_factor_value: Annotated[float, "manual_green_factor"],
    manual_blue_factor_value: Annotated[float, "manual_blue_factor"],
    background_low_value: Annotated[float, "background_low"],
    background_high_value: Annotated[float, "background_high"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind ColorCalibration parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        white_low_value: White lower limit.
        white_high_value: White upper limit.
        is_structure_detection_enabled: Detect structures.
        structure_layers_value: Structure layers.
        noise_layers_value: Noise layers.
        is_manual_white_balance_enabled: Manual balance.
        manual_red_factor_value: Red factor.
        manual_green_factor_value: Green factor.
        manual_blue_factor_value: Blue factor.
        background_low_value: Background lower limit.
        background_high_value: Background upper limit.
        is_mask_inverted: Reverse the optional protection mask.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if white_low_value >= white_high_value or background_low_value >= background_high_value:
        raise ValueError("Invalid ColorCalibration range: check whiteLow, whiteHigh, backgroundLow, backgroundHigh")
    pixinsight_frame_adapter.run_view_process(
        "ColorCalibration",
        is_mask_inverted=is_mask_inverted,
        whiteLow=white_low_value,
        whiteHigh=white_high_value,
        structureDetection=is_structure_detection_enabled,
        structureLayers=structure_layers_value,
        noiseLayers=noise_layers_value,
        manualWhiteBalance=is_manual_white_balance_enabled,
        manualRedFactor=manual_red_factor_value,
        manualGreenFactor=manual_green_factor_value,
        manualBlueFactor=manual_blue_factor_value,
        backgroundLow=background_low_value,
        backgroundHigh=background_high_value,
    )


PIXINSIGHT_COLOR_CALIBRATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightColorCalibration",
    title={"en": "PixInsight Color Calibration", "zh": "PixInsight 颜色校准"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Calibrate a linear RGB image against white and background samples.", "zh": "按白参考和背景采样校准线性 RGB。"},
    search_aliases=["ColorCalibration"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("white_low", "White lower limit", "白参考下限", 0.0, 0, 1, 0.001),
        create_process_control("white_high", "White upper limit", "白参考上限", 0.9, 0, 1, 0.001),
        create_process_control("structure_detection", "Detect structures", "检测结构", True),
        create_process_control("structure_layers", "Structure layers", "结构层数", 5, 2, 10, 1),
        create_process_control("noise_layers", "Noise layers", "噪声层数", 1, 0, 5, 1),
        create_process_control("manual_white_balance", "Manual balance", "手动白平衡", False),
        create_process_control("manual_red_factor", "Red factor", "红色系数", 1.0, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("manual_green_factor", "Green factor", "绿色系数", 1.0, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("manual_blue_factor", "Blue factor", "蓝色系数", 1.0, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("background_low", "Background lower limit", "背景下限", 0.0, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("background_high", "Background upper limit", "背景上限", 0.1, 0, 1, 0.0001, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_color_calibration_node,
)
