"""Stretch a linear image iteratively while protecting highlights."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_masked_stretch_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    target_background_value: Annotated[float, "target_background"],
    number_of_iterations_value: Annotated[int, "number_of_iterations"],
    clipping_fraction_value: Annotated[float, "clipping_fraction"],
    background_low_value: Annotated[float, "background_low"],
    background_high_value: Annotated[float, "background_high"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind MaskedStretch parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        target_background_value: Target background.
        number_of_iterations_value: Iterations.
        clipping_fraction_value: Clipping fraction.
        background_low_value: Background lower limit.
        background_high_value: Background upper limit.
        is_mask_inverted: Reverse the optional protection mask.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if background_low_value >= background_high_value:
        raise ValueError("Invalid MaskedStretch range: check backgroundLow, backgroundHigh")
    pixinsight_frame_adapter.run_view_process(
        "MaskedStretch",
        is_mask_inverted=is_mask_inverted,
        targetBackground=target_background_value,
        numberOfIterations=number_of_iterations_value,
        clippingFraction=clipping_fraction_value,
        backgroundLow=background_low_value,
        backgroundHigh=background_high_value,
    )


PIXINSIGHT_MASKED_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightMaskedStretch",
    title={"en": "PixInsight Masked Stretch", "zh": "PixInsight 蒙版拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Stretch a linear image iteratively while protecting highlights.", "zh": "逐次拉伸线性图像，同时保护高光。"},
    search_aliases=["MaskedStretch"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("target_background", "Target background", "目标背景", 0.125, 0, 1, 0.001),
        create_process_control("number_of_iterations", "Iterations", "迭代次数", 100, 1, 1000, 1),
        create_process_control("clipping_fraction", "Clipping fraction", "截断比例", 0.0005, 0, 1, 0.00001),
        create_process_control("background_low", "Background lower limit", "背景下限", 0.0, 0, 1, 0.0001),
        create_process_control("background_high", "Background upper limit", "背景上限", 0.05, 0, 1, 0.0001),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_masked_stretch_node,
)
