"""Match the target to a reference of identical size and channels."""

from typing import Annotated

from astrophoto.nodes import IMAGE_PATH_TYPE, BatchExecutionPolicy, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_linear_fit_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    reject_low_value: Annotated[float, "reject_low"],
    reject_high_value: Annotated[float, "reject_high"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind LinearFit parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        reject_low_value: Reject low.
        reject_high_value: Reject high.
        is_mask_inverted: Reverse the optional protection mask.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if reject_low_value >= reject_high_value:
        raise ValueError("Invalid LinearFit range: check rejectLow, rejectHigh")
    pixinsight_frame_adapter.run_view_process(
        "LinearFit",
        is_mask_inverted=is_mask_inverted,
        rejectLow=reject_low_value,
        rejectHigh=reject_high_value,
    )


PIXINSIGHT_LINEAR_FIT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightLinearFit",
    title={"en": "PixInsight Linear Fit", "zh": "PixInsight 线性拟合"},
    category={"en": "Integration", "zh": "叠加与归一化"},
    description={
        "en": "Match the target to a reference of identical size and channels.",
        "zh": "将目标图的亮度拟合到尺寸与通道一致的参考图。",
    },
    search_aliases=["LinearFit"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "reference": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Reference path", "zh": "参考图像路径"}),
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("reject_low", "Reject low", "剔除下限", 0.0, 0, 1, 0.001),
        create_process_control("reject_high", "Reject high", "剔除上限", 0.92, 0, 1, 0.001),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_linear_fit_node,
)
