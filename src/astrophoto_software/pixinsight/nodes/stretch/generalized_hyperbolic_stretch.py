"""Control contrast around a symmetry point with GHS."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_generalized_hyperbolic_stretch_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    stretch_type_value: Annotated[str, "stretch_type"],
    stretch_channel_value: Annotated[str, "stretch_channel"],
    is_inverse_enabled: Annotated[bool, "inverse"],
    stretch_factor_value: Annotated[float, "stretch_factor"],
    local_intensity_value: Annotated[float, "local_intensity"],
    symmetry_point_value: Annotated[float, "symmetry_point"],
    shadow_protection_value: Annotated[float, "shadow_protection"],
    highlight_protection_value: Annotated[float, "highlight_protection"],
    black_point_value: Annotated[float, "black_point"],
    white_point_value: Annotated[float, "white_point"],
    colour_blend_value: Annotated[float, "colour_blend"],
    clip_type_value: Annotated[str, "clip_type"],
    is_rgb_working_space_enabled: Annotated[bool, "use_rgb_working_space"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind GeneralizedHyperbolicStretch parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        stretch_type_value: Stretch type.
        stretch_channel_value: Channel.
        is_inverse_enabled: Inverse.
        stretch_factor_value: Stretch factor.
        local_intensity_value: Local intensity.
        symmetry_point_value: Symmetry point.
        shadow_protection_value: Shadow protection.
        highlight_protection_value: Highlight protection.
        black_point_value: Black point.
        white_point_value: White point.
        colour_blend_value: Color blend.
        clip_type_value: Clipping.
        is_rgb_working_space_enabled: Use RGB working space.
        is_mask_inverted: Reverse the optional protection mask.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if black_point_value >= white_point_value or not shadow_protection_value <= symmetry_point_value <= highlight_protection_value:
        raise ValueError(
            "Invalid GeneralizedHyperbolicStretch range: check blackPoint, whitePoint, shadowProtection, symmetryPoint, highlightProtection"
        )
    pixinsight_frame_adapter.run_view_process(
        "GeneralizedHyperbolicStretch",
        is_mask_inverted=is_mask_inverted,
        stretchType={"ST_GeneralisedHyperbolic": 0, "ST_MidtonesTransfer": 1, "ST_Arcsinh": 2, "ST_PowerLaw": 3, "ST_Linear": 4}[
            stretch_type_value
        ],
        stretchChannel={"SC_RGB": 3, "SC_Red": 0, "SC_Green": 1, "SC_Blue": 2, "SC_Lightness": 4, "SC_Saturation": 5, "SC_Colour": 6}[
            stretch_channel_value
        ],
        inverse=is_inverse_enabled,
        stretchFactor=stretch_factor_value,
        localIntensity=local_intensity_value,
        symmetryPoint=symmetry_point_value,
        shadowProtection=shadow_protection_value,
        highlightProtection=highlight_protection_value,
        blackPoint=black_point_value,
        whitePoint=white_point_value,
        colourBlend=colour_blend_value,
        clipType={"CT_Clip": 0, "CT_Rescale": 1, "CT_RGBBlend": 2, "CT_RescaleGlobal": 3}[clip_type_value],
        useRGBWorkingSpace=is_rgb_working_space_enabled,
    )


PIXINSIGHT_GENERALIZED_HYPERBOLIC_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightGeneralizedHyperbolicStretch",
    title={"en": "PixInsight Generalized Hyperbolic Stretch", "zh": "PixInsight 广义双曲拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Control contrast around a symmetry point with GHS.", "zh": "以对称点为中心调节对比度，保护暗部和高光。"},
    search_aliases=["GeneralizedHyperbolicStretch", "GHS"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "stretch_type",
            "Stretch type",
            "拉伸类型",
            "ST_GeneralisedHyperbolic",
            choice_option_values=("ST_GeneralisedHyperbolic", "ST_MidtonesTransfer", "ST_Arcsinh", "ST_PowerLaw", "ST_Linear"),
        ),
        create_process_control(
            "stretch_channel",
            "Channel",
            "处理通道",
            "SC_RGB",
            choice_option_values=("SC_RGB", "SC_Red", "SC_Green", "SC_Blue", "SC_Lightness", "SC_Saturation", "SC_Colour"),
        ),
        create_process_control("inverse", "Inverse", "逆变换", False),
        create_process_control("stretch_factor", "Stretch factor", "拉伸强度", 0.0, 0, 10, 0.01),
        create_process_control("local_intensity", "Local intensity", "局部强度", 0.0, -5, 15, 0.01),
        create_process_control("symmetry_point", "Symmetry point", "对称点", 0.0, 0, 1, 0.0001),
        create_process_control("shadow_protection", "Shadow protection", "暗部保护", 0.0, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("highlight_protection", "Highlight protection", "高光保护", 1.0, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("black_point", "Black point", "黑场", 0.0, -1, 1, 0.001, is_advanced_control=True),
        create_process_control("white_point", "White point", "白场", 1.0, 0, 2, 0.001, is_advanced_control=True),
        create_process_control("colour_blend", "Color blend", "颜色混合", 1.0, 0, 1, 0.001, is_advanced_control=True),
        create_process_control(
            "clip_type",
            "Clipping",
            "越界处理",
            "CT_RGBBlend",
            choice_option_values=("CT_Clip", "CT_Rescale", "CT_RGBBlend", "CT_RescaleGlobal"),
            is_advanced_control=True,
        ),
        create_process_control("use_rgb_working_space", "Use RGB working space", "使用 RGB 工作空间", False, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_generalized_hyperbolic_stretch_node,
)
