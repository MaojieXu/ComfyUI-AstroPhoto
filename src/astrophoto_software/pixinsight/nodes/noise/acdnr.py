"""Denoise lightness and chrominance separately."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_acdnr_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    is_apply_to_lightness_enabled: Annotated[bool, "apply_to_lightness"],
    is_apply_to_chrominance_enabled: Annotated[bool, "apply_to_chrominance"],
    lightness_sigma_value: Annotated[float, "sigma_l"],
    lightness_blend_amount: Annotated[float, "amount_l"],
    lightness_shape_value: Annotated[float, "shape_l"],
    lightness_iteration_count: Annotated[int, "iterations_l"],
    is_lightness_star_protection_enabled: Annotated[bool, "star_protection_l"],
    lightness_star_threshold: Annotated[float, "star_threshold_l"],
    is_lightness_mask_enabled: Annotated[bool, "use_mask_l"],
    chrominance_sigma_value: Annotated[float, "sigma_c"],
    chrominance_blend_amount: Annotated[float, "amount_c"],
    chrominance_shape_value: Annotated[float, "shape_c"],
    chrominance_iteration_count: Annotated[int, "iterations_c"],
    is_chrominance_star_protection_enabled: Annotated[bool, "star_protection_c"],
    chrominance_star_threshold: Annotated[float, "star_threshold_c"],
    is_chrominance_mask_enabled: Annotated[bool, "use_mask_c"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind ACDNR parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        is_apply_to_lightness_enabled: Lightness.
        is_apply_to_chrominance_enabled: Chrominance.
        lightness_sigma_value: L Sigma.
        lightness_blend_amount: L Amount.
        lightness_shape_value: L Shape.
        lightness_iteration_count: L Iterations.
        is_lightness_star_protection_enabled: L Protect stars.
        lightness_star_threshold: L Star threshold.
        is_lightness_mask_enabled: L Internal mask.
        chrominance_sigma_value: C Sigma.
        chrominance_blend_amount: C Amount.
        chrominance_shape_value: C Shape.
        chrominance_iteration_count: C Iterations.
        is_chrominance_star_protection_enabled: C Protect stars.
        chrominance_star_threshold: C Star threshold.
        is_chrominance_mask_enabled: C Internal mask.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "ACDNR",
        is_mask_inverted=is_mask_inverted,
        applyToLightness=is_apply_to_lightness_enabled,
        applyToChrominance=is_apply_to_chrominance_enabled,
        sigmaL=lightness_sigma_value,
        amountL=lightness_blend_amount,
        shapeL=lightness_shape_value,
        iterationsL=lightness_iteration_count,
        starProtectionL=is_lightness_star_protection_enabled,
        starThresholdL=lightness_star_threshold,
        useMaskL=is_lightness_mask_enabled,
        sigmaC=chrominance_sigma_value,
        amountC=chrominance_blend_amount,
        shapeC=chrominance_shape_value,
        iterationsC=chrominance_iteration_count,
        starProtectionC=is_chrominance_star_protection_enabled,
        starThresholdC=chrominance_star_threshold,
        useMaskC=is_chrominance_mask_enabled,
    )


PIXINSIGHT_ACDNR_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightACDNR",
    title={"en": "PixInsight ACDNR", "zh": "PixInsight 自适应降噪"},
    category={"en": "Noise reduction", "zh": "降噪"},
    description={"en": "Denoise lightness and chrominance separately.", "zh": "独立调整亮度与色度降噪。"},
    search_aliases=["ACDNR"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("apply_to_lightness", "Lightness", "处理亮度", True),
        create_process_control("apply_to_chrominance", "Chrominance", "处理色度", True),
        create_process_control("sigma_l", "L Sigma", "亮度标准差", 1.5, 0.1, 100, 0.1),
        create_process_control("amount_l", "L Amount", "亮度强度", 0.9, 0, 1, 0.01),
        create_process_control("shape_l", "L Shape", "亮度形状", 0.5, 0.01, 1, 0.01),
        create_process_control("iterations_l", "L Iterations", "亮度迭代次数", 3, 1, 20, 1),
        create_process_control("star_protection_l", "L Protect stars", "亮度保护星点", True, is_advanced_control=True),
        create_process_control("star_threshold_l", "L Star threshold", "亮度星点阈值", 0.03, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("use_mask_l", "L Internal mask", "亮度内置蒙版", False, is_advanced_control=True),
        create_process_control("sigma_c", "C Sigma", "色度标准差", 2.0, 0.1, 100, 0.1, is_advanced_control=True),
        create_process_control("amount_c", "C Amount", "色度强度", 1.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("shape_c", "C Shape", "色度形状", 0.5, 0.01, 1, 0.01, is_advanced_control=True),
        create_process_control("iterations_c", "C Iterations", "色度迭代次数", 3, 1, 20, 1, is_advanced_control=True),
        create_process_control("star_protection_c", "C Protect stars", "色度保护星点", True, is_advanced_control=True),
        create_process_control("star_threshold_c", "C Star threshold", "色度星点阈值", 0.03, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("use_mask_c", "C Internal mask", "色度内置蒙版", False, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_acdnr_node,
)
