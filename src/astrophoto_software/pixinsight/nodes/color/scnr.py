"""Suppress a selected color cast in RGB images."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_scnr_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    color_to_remove_value: Annotated[str, "color_to_remove"],
    noise_reduction_amount: Annotated[float, "amount"],
    protection_method_value: Annotated[str, "protection_method"],
    is_preserve_lightness_enabled: Annotated[bool, "preserve_lightness"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind SCNR parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        color_to_remove_value: Color to remove.
        noise_reduction_amount: Amount.
        protection_method_value: Protection.
        is_preserve_lightness_enabled: Preserve lightness.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "SCNR",
        is_mask_inverted=is_mask_inverted,
        colorToRemove={"Red": 0, "Green": 1, "Blue": 2}[color_to_remove_value],
        amount=noise_reduction_amount,
        protectionMethod={"AverageNeutral": 2, "MaximumNeutral": 3, "MinimumNeutral": 4, "AdditiveMask": 1, "MaximumMask": 0}[
            protection_method_value
        ],
        preserveLightness=is_preserve_lightness_enabled,
    )


PIXINSIGHT_SCNR_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightSCNR",
    title={"en": "PixInsight SCNR", "zh": "PixInsight SCNR 去色噪"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Suppress a selected color cast in RGB images.", "zh": "抑制 RGB 图像中的指定色偏。"},
    search_aliases=["SCNR"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "color_to_remove", "Color to remove", "要抑制的颜色", "Green", choice_option_values=("Red", "Green", "Blue")
        ),
        create_process_control(
            "amount", "Amount", "强度", 1.0, 0, 1, 0.01, help_text_pair=("Reduce if neutral stars shift color.", "星点偏色时降低强度。")
        ),
        create_process_control(
            "protection_method",
            "Protection",
            "保护方式",
            "AverageNeutral",
            choice_option_values=("AverageNeutral", "MaximumNeutral", "MinimumNeutral", "AdditiveMask", "MaximumMask"),
        ),
        create_process_control("preserve_lightness", "Preserve lightness", "保留亮度", True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_scnr_node,
)
