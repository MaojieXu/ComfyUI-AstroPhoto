"""Enhance small details with optional deringing."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_unsharp_mask_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    sharpening_sigma_value: Annotated[float, "sigma"],
    sharpening_blend_amount: Annotated[float, "amount"],
    is_use_luminance_enabled: Annotated[bool, "use_luminance"],
    is_linear_enabled: Annotated[bool, "linear"],
    is_deringing_enabled: Annotated[bool, "deringing"],
    deringing_dark_value: Annotated[float, "deringing_dark"],
    deringing_bright_value: Annotated[float, "deringing_bright"],
    range_low_value: Annotated[float, "range_low"],
    range_high_value: Annotated[float, "range_high"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind UnsharpMask parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        sharpening_sigma_value: Sigma.
        sharpening_blend_amount: Amount.
        is_use_luminance_enabled: Use luminance.
        is_linear_enabled: Linear.
        is_deringing_enabled: Deringing.
        deringing_dark_value: Dark protection.
        deringing_bright_value: Bright protection.
        range_low_value: Low range.
        range_high_value: High range.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "UnsharpMask",
        is_mask_inverted=is_mask_inverted,
        sigma=sharpening_sigma_value,
        amount=sharpening_blend_amount,
        useLuminance=is_use_luminance_enabled,
        linear=is_linear_enabled,
        deringing=is_deringing_enabled,
        deringingDark=deringing_dark_value,
        deringingBright=deringing_bright_value,
        rangeLow=range_low_value,
        rangeHigh=range_high_value,
    )


PIXINSIGHT_UNSHARP_MASK_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightUnsharpMask",
    title={"en": "PixInsight Unsharp Mask", "zh": "PixInsight 非锐化蒙版"},
    category={"en": "Detail", "zh": "细节"},
    description={"en": "Enhance small details with optional deringing.", "zh": "增强细节，可抑制星点周围的振铃。"},
    search_aliases=["UnsharpMask"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("sigma", "Sigma", "标准差", 2.0, 0.1, 100, 0.1),
        create_process_control("amount", "Amount", "强度", 0.8, 0, 1, 0.01),
        create_process_control("use_luminance", "Use luminance", "处理亮度", True),
        create_process_control("linear", "Linear", "线性处理", False),
        create_process_control("deringing", "Deringing", "去振铃", False),
        create_process_control("deringing_dark", "Dark protection", "暗部保护", 0.1, 0, 1, 0.01),
        create_process_control("deringing_bright", "Bright protection", "亮部保护", 0.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("range_low", "Low range", "暗部扩展", 0.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("range_high", "High range", "高光扩展", 0.0, 0, 1, 0.01, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_unsharp_mask_node,
)
