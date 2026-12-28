"""Generate a star mask using multiscale detection."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_star_mask_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    shadows_clipping_value: Annotated[float, "shadows_clipping"],
    midtones_balance_value: Annotated[float, "midtones_balance"],
    highlights_clipping_value: Annotated[float, "highlights_clipping"],
    wavelet_layers_value: Annotated[int, "wavelet_layers"],
    is_structure_contours_enabled: Annotated[bool, "structure_contours"],
    noise_threshold_value: Annotated[float, "noise_threshold"],
    is_aggregate_structures_enabled: Annotated[bool, "aggregate_structures"],
    is_binarize_structures_enabled: Annotated[bool, "binarize_structures"],
    large_scale_growth_value: Annotated[int, "large_scale_growth"],
    small_scale_growth_value: Annotated[int, "small_scale_growth"],
    growth_compensation_value: Annotated[int, "growth_compensation"],
    mask_smoothness_value: Annotated[int, "smoothness"],
    is_invert_enabled: Annotated[bool, "invert"],
    mask_truncation_value: Annotated[float, "truncation"],
    mask_limit_value: Annotated[float, "limit"],
) -> None:
    """Bind StarMask parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        shadows_clipping_value: Shadows.
        midtones_balance_value: Midtones.
        highlights_clipping_value: Highlights.
        wavelet_layers_value: Wavelet layers.
        is_structure_contours_enabled: Contours.
        noise_threshold_value: Noise threshold.
        is_aggregate_structures_enabled: Aggregate structures.
        is_binarize_structures_enabled: Binarize structures.
        large_scale_growth_value: Large scale growth.
        small_scale_growth_value: Small scale growth.
        growth_compensation_value: Compensation.
        mask_smoothness_value: Smoothness.
        is_invert_enabled: Invert.
        mask_truncation_value: Truncation.
        mask_limit_value: Limit.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if shadows_clipping_value >= highlights_clipping_value:
        raise ValueError("Invalid StarMask range: check shadowsClipping, highlightsClipping")
    pixinsight_frame_adapter.run_view_process(
        "StarMask",
        shadowsClipping=shadows_clipping_value,
        midtonesBalance=midtones_balance_value,
        highlightsClipping=highlights_clipping_value,
        waveletLayers=wavelet_layers_value,
        structureContours=is_structure_contours_enabled,
        noiseThreshold=noise_threshold_value,
        aggregateStructures=is_aggregate_structures_enabled,
        binarizeStructures=is_binarize_structures_enabled,
        largeScaleGrowth=large_scale_growth_value,
        smallScaleGrowth=small_scale_growth_value,
        growthCompensation=growth_compensation_value,
        smoothness=mask_smoothness_value,
        invert=is_invert_enabled,
        truncation=mask_truncation_value,
        limit=mask_limit_value,
    )


PIXINSIGHT_STAR_MASK_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightStarMask",
    title={"en": "PixInsight Star Mask", "zh": "PixInsight 星点蒙版"},
    category={"en": "Masks", "zh": "蒙版"},
    description={"en": "Generate a star mask using multiscale detection.", "zh": "通过多尺度检测提取星点蒙版。"},
    search_aliases=["StarMask"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("shadows_clipping", "Shadows", "暗部截断", 0.0, 0, 1, 0.001),
        create_process_control("midtones_balance", "Midtones", "中间调", 0.5, 0, 1, 0.001),
        create_process_control("highlights_clipping", "Highlights", "高光截断", 1.0, 0, 1, 0.001),
        create_process_control("wavelet_layers", "Wavelet layers", "小波层数", 5, 2, 12, 1),
        create_process_control("structure_contours", "Contours", "结构轮廓", False),
        create_process_control("noise_threshold", "Noise threshold", "噪声阈值", 0.1, 0, 1, 0.001),
        create_process_control("aggregate_structures", "Aggregate structures", "聚合结构", False, is_advanced_control=True),
        create_process_control("binarize_structures", "Binarize structures", "二值化结构", False, is_advanced_control=True),
        create_process_control("large_scale_growth", "Large scale growth", "大尺度扩张", 2, 0, 10, 1, is_advanced_control=True),
        create_process_control("small_scale_growth", "Small scale growth", "小尺度扩张", 1, 0, 10, 1, is_advanced_control=True),
        create_process_control("growth_compensation", "Compensation", "扩张补偿", 2, 0, 10, 1, is_advanced_control=True),
        create_process_control("smoothness", "Smoothness", "平滑度", 16, 0, 100, 1, is_advanced_control=True),
        create_process_control("invert", "Invert", "反相", False, is_advanced_control=True),
        create_process_control("truncation", "Truncation", "截断", 1.0, 0, 1, 0.001, is_advanced_control=True),
        create_process_control("limit", "Limit", "上限", 1.0, 0, 1, 0.001, is_advanced_control=True),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_star_mask_node,
)
