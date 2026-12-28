"""Reduce noise while protecting edges."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_tgv_denoise_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    is_rgbk_mode_enabled: Annotated[bool, "rgbk_mode"],
    is_lightness_filter_enabled: Annotated[bool, "filter_enabled_l"],
    lightness_filter_strength: Annotated[float, "strength_l"],
    lightness_edge_protection: Annotated[float, "edge_protection_l"],
    lightness_smoothness_value: Annotated[float, "smoothness_l"],
    maximum_lightness_iterations: Annotated[int, "max_iterations_l"],
    is_lightness_convergence_enabled: Annotated[bool, "convergence_enabled_l"],
    lightness_convergence_limit: Annotated[float, "convergence_limit_l"],
    is_chrominance_filter_enabled: Annotated[bool, "filter_enabled_c"],
    chrominance_filter_strength: Annotated[float, "strength_c"],
    chrominance_edge_protection: Annotated[float, "edge_protection_c"],
    chrominance_smoothness_value: Annotated[float, "smoothness_c"],
    maximum_chrominance_iterations: Annotated[int, "max_iterations_c"],
    is_chrominance_convergence_enabled: Annotated[bool, "convergence_enabled_c"],
    chrominance_convergence_limit: Annotated[float, "convergence_limit_c"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind TGVDenoise parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        is_rgbk_mode_enabled: RGB/K mode.
        is_lightness_filter_enabled: L Filter.
        lightness_filter_strength: L Strength.
        lightness_edge_protection: L Edge protection.
        lightness_smoothness_value: L Smoothness.
        maximum_lightness_iterations: L Iterations.
        is_lightness_convergence_enabled: L Use convergence.
        lightness_convergence_limit: L Convergence limit.
        is_chrominance_filter_enabled: C Filter.
        chrominance_filter_strength: C Strength.
        chrominance_edge_protection: C Edge protection.
        chrominance_smoothness_value: C Smoothness.
        maximum_chrominance_iterations: C Iterations.
        is_chrominance_convergence_enabled: C Use convergence.
        chrominance_convergence_limit: C Convergence limit.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "TGVDenoise",
        is_mask_inverted=is_mask_inverted,
        rgbkMode=is_rgbk_mode_enabled,
        filterEnabledL=is_lightness_filter_enabled,
        strengthL=lightness_filter_strength,
        edgeProtectionL=lightness_edge_protection,
        smoothnessL=lightness_smoothness_value,
        maxIterationsL=maximum_lightness_iterations,
        convergenceEnabledL=is_lightness_convergence_enabled,
        convergenceLimitL=lightness_convergence_limit,
        filterEnabledC=is_chrominance_filter_enabled,
        strengthC=chrominance_filter_strength,
        edgeProtectionC=chrominance_edge_protection,
        smoothnessC=chrominance_smoothness_value,
        maxIterationsC=maximum_chrominance_iterations,
        convergenceEnabledC=is_chrominance_convergence_enabled,
        convergenceLimitC=chrominance_convergence_limit,
    )


PIXINSIGHT_TGV_DENOISE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightTGVDenoise",
    title={"en": "PixInsight TGV Denoise", "zh": "PixInsight TGV 降噪"},
    category={"en": "Noise reduction", "zh": "降噪"},
    description={"en": "Reduce noise while protecting edges.", "zh": "通过全变分处理抑制噪声并保护边缘。"},
    search_aliases=["TGVDenoise"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("rgbk_mode", "RGB/K mode", "RGB/K 模式", True),
        create_process_control("filter_enabled_l", "L Filter", "亮度启用", True),
        create_process_control("strength_l", "L Strength", "亮度强度", 5.0, 0, 1000, 0.01),
        create_process_control("edge_protection_l", "L Edge protection", "亮度边缘保护", 0.002, 0, 1, 0.0001),
        create_process_control("smoothness_l", "L Smoothness", "亮度平滑度", 2.0, 0, 10, 0.01),
        create_process_control("max_iterations_l", "L Iterations", "亮度迭代次数", 100, 1, 1000, 1),
        create_process_control("convergence_enabled_l", "L Use convergence", "亮度收敛检测", False, is_advanced_control=True),
        create_process_control("convergence_limit_l", "L Convergence limit", "亮度收敛阈值", 0.004, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("filter_enabled_c", "C Filter", "色度启用", True, is_advanced_control=True),
        create_process_control("strength_c", "C Strength", "色度强度", 7.0, 0, 1000, 0.01, is_advanced_control=True),
        create_process_control("edge_protection_c", "C Edge protection", "色度边缘保护", 0.003, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("smoothness_c", "C Smoothness", "色度平滑度", 2.0, 0, 10, 0.01, is_advanced_control=True),
        create_process_control("max_iterations_c", "C Iterations", "色度迭代次数", 100, 1, 1000, 1, is_advanced_control=True),
        create_process_control("convergence_enabled_c", "C Use convergence", "色度收敛检测", False, is_advanced_control=True),
        create_process_control("convergence_limit_c", "C Convergence limit", "色度收敛阈值", 0.004, 0, 1, 0.0001, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_tgv_denoise_node,
)
