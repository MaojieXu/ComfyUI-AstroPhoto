"""Calibrate each frame with the connected bias, dark or flat masters."""

from typing import Annotated

from astrophoto.nodes import IMAGE_PATH_TYPE, BatchExecutionPolicy, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_image_calibration_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    is_enable_cfa_enabled: Annotated[bool, "enable_cfa"],
    cfa_pattern_value: Annotated[str, "cfa_pattern"],
    is_optimize_darks_enabled: Annotated[bool, "optimize_darks"],
    dark_optimization_low_value: Annotated[float, "dark_optimization_low"],
    dark_optimization_window_value: Annotated[int, "dark_optimization_window"],
    is_calibrate_dark_enabled: Annotated[bool, "calibrate_dark"],
    is_calibrate_flat_enabled: Annotated[bool, "calibrate_flat"],
    is_cfa_flat_scaling_separate: Annotated[bool, "separate_cfa_flat_scaling_factors"],
    flat_scale_clipping_factor_value: Annotated[float, "flat_scale_clipping_factor"],
    input_pedestal_value: Annotated[int, "pedestal"],
    output_pedestal_value: Annotated[int, "output_pedestal"],
) -> None:
    """Bind ImageCalibration parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        is_enable_cfa_enabled: CFA image.
        cfa_pattern_value: CFA pattern.
        is_optimize_darks_enabled: Optimize darks.
        dark_optimization_low_value: Dark threshold.
        dark_optimization_window_value: Optimization window.
        is_calibrate_dark_enabled: Calibrate master dark.
        is_calibrate_flat_enabled: Calibrate master flat.
        is_cfa_flat_scaling_separate: Separate CFA flat scaling.
        flat_scale_clipping_factor_value: Flat clipping factor.
        input_pedestal_value: Input pedestal.
        output_pedestal_value: Output pedestal.
    """
    pixinsight_frame_adapter.run_view_process(
        "ImageCalibration",
        enableCFA=is_enable_cfa_enabled,
        cfaPattern={"RGGB": 1, "BGGR": 2, "GBRG": 3, "GRBG": 4, "GRGB": 5, "GBGR": 6, "RGBG": 7, "BGRG": 8}[cfa_pattern_value],
        optimizeDarks=is_optimize_darks_enabled,
        darkOptimizationLow=dark_optimization_low_value,
        darkOptimizationWindow=dark_optimization_window_value,
        calibrateDark=is_calibrate_dark_enabled,
        calibrateFlat=is_calibrate_flat_enabled,
        separateCFAFlatScalingFactors=is_cfa_flat_scaling_separate,
        flatScaleClippingFactor=flat_scale_clipping_factor_value,
        pedestal=input_pedestal_value,
        outputPedestal=output_pedestal_value,
        pedestalMode=0,
        evaluateNoise=False,
        evaluateSignal=False,
        onError=1,
        noGUIMessages=True,
    )


PIXINSIGHT_IMAGE_CALIBRATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightImageCalibration",
    title={"en": "PixInsight Image Calibration", "zh": "PixInsight 图像校准"},
    category={"en": "Image processing", "zh": "图像处理"},
    description={
        "en": "Calibrate each frame with the connected bias, dark or flat masters.",
        "zh": "至少连接一张同尺寸主偏置、主暗场或主平场，逐帧校准。",
    },
    search_aliases=["ImageCalibration"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "bias": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Master bias path", "zh": "主偏置路径"}, is_port_required=False),
        "dark": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Master dark path", "zh": "主暗场路径"}, is_port_required=False),
        "flat": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Master flat path", "zh": "主平场路径"}, is_port_required=False),
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("enable_cfa", "CFA image", "滤色阵列图像", False),
        create_process_control(
            "cfa_pattern",
            "CFA pattern",
            "滤色阵列",
            "RGGB",
            choice_option_values=("RGGB", "BGGR", "GBRG", "GRBG", "GRGB", "GBGR", "RGBG", "BGRG"),
        ),
        create_process_control("optimize_darks", "Optimize darks", "优化暗场", True),
        create_process_control("dark_optimization_low", "Dark threshold", "暗场阈值", 3.0, 0, 10, 0.1),
        create_process_control("dark_optimization_window", "Optimization window", "优化窗口", 0, 0, 65535, 1),
        create_process_control("calibrate_dark", "Calibrate master dark", "校准主暗场", False),
        create_process_control("calibrate_flat", "Calibrate master flat", "校准主平场", False, is_advanced_control=True),
        create_process_control(
            "separate_cfa_flat_scaling_factors", "Separate CFA flat scaling", "按 CFA 分量缩放平场", True, is_advanced_control=True
        ),
        create_process_control(
            "flat_scale_clipping_factor", "Flat clipping factor", "平场截断系数", 0.05, 0, 0.25, 0.01, is_advanced_control=True
        ),
        create_process_control("pedestal", "Input pedestal", "输入基值", 0, 0, 65535, 1, is_advanced_control=True),
        create_process_control("output_pedestal", "Output pedestal", "输出基值", 0, 0, 65535, 1, is_advanced_control=True),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_image_calibration_node,
)
