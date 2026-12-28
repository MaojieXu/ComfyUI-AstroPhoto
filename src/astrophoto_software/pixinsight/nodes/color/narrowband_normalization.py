"""Balance narrowband RGB palettes."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_narrowband_normalization_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    narrowband_palette_name: Annotated[str, "palette"],
    lightness_source_name: Annotated[str, "lightness"],
    blend_mode_value: Annotated[str, "blend_mode"],
    ha_blend_value: Annotated[float, "ha_blend"],
    green_removal_amount: Annotated[float, "scnr"],
    o3_boost_value: Annotated[float, "o3_boost"],
    s2_boost_value: Annotated[float, "s2_boost"],
    shadow_pointment_value: Annotated[float, "shadow_pointment"],
    highlight_reduction_value: Annotated[float, "highlight_reduction"],
    output_brightness_value: Annotated[float, "brightness"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind NarrowbandNormalization parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        narrowband_palette_name: Palette.
        lightness_source_name: Lightness.
        blend_mode_value: Blend mode.
        ha_blend_value: Ha blend.
        green_removal_amount: SCNR.
        o3_boost_value: OIII boost.
        s2_boost_value: SII boost.
        shadow_pointment_value: Shadows.
        highlight_reduction_value: Highlight reduction.
        output_brightness_value: Brightness.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "NarrowbandNormalization",
        is_mask_inverted=is_mask_inverted,
        palette={"Palette_HOO": 0, "Palette_SHO": 1, "Palette_HSO": 2, "Palette_HOS": 3}[narrowband_palette_name],
        lightness={"Lightness_Off": 0, "Lightness_Preserve": 1, "Lightness_Ha": 2, "Lightness_OIII": 3, "Lightness_SII": 4}[
            lightness_source_name
        ],
        blendMode={"Blend_Mode1": 0, "Blend_Mode2": 1}[blend_mode_value],
        haBlend=ha_blend_value,
        scnr=green_removal_amount,
        o3Boost=o3_boost_value,
        s2Boost=s2_boost_value,
        ShadowPointment=shadow_pointment_value,
        highlightReduction=highlight_reduction_value,
        brightness=output_brightness_value,
    )


PIXINSIGHT_NARROWBAND_NORMALIZATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightNarrowbandNormalization",
    title={"en": "PixInsight Narrowband Normalization", "zh": "PixInsight 窄带归一化"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Balance narrowband RGB palettes.", "zh": "平衡窄带合成图的色彩和亮度。"},
    search_aliases=["NarrowbandNormalization"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "palette", "Palette", "调色板", "Palette_HOO", choice_option_values=("Palette_HOO", "Palette_SHO", "Palette_HSO", "Palette_HOS")
        ),
        create_process_control(
            "lightness",
            "Lightness",
            "亮度来源",
            "Lightness_Off",
            choice_option_values=("Lightness_Off", "Lightness_Preserve", "Lightness_Ha", "Lightness_OIII", "Lightness_SII"),
        ),
        create_process_control("blend_mode", "Blend mode", "混合模式", "Blend_Mode1", choice_option_values=("Blend_Mode1", "Blend_Mode2")),
        create_process_control("ha_blend", "Ha blend", "Ha 混合", 0.0, 0, 1, 0.01),
        create_process_control("scnr", "SCNR", "抑制绿色", 0.0, 0, 1, 0.01),
        create_process_control("o3_boost", "OIII boost", "OIII 增强", 0.0, 0, 1, 0.01),
        create_process_control("s2_boost", "SII boost", "SII 增强", 0.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("shadow_pointment", "Shadows", "暗部", 0.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("highlight_reduction", "Highlight reduction", "高光压缩", 0.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("brightness", "Brightness", "亮度", 0.0, 0, 1, 0.01, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_narrowband_normalization_node,
)
