"""Enhance local contrast on a selected spatial scale."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_local_histogram_equalization_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    kernel_radius_pixels: Annotated[int, "radius"],
    histogram_bins_value: Annotated[str, "histogram_bins"],
    slope_limit_value: Annotated[float, "slope_limit"],
    equalization_blend_amount: Annotated[float, "amount"],
    is_circular_kernel_enabled: Annotated[bool, "circular_kernel"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind LocalHistogramEqualization parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        kernel_radius_pixels: Radius.
        histogram_bins_value: Histogram bins.
        slope_limit_value: Contrast limit.
        equalization_blend_amount: Amount.
        is_circular_kernel_enabled: Circular kernel.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "LocalHistogramEqualization",
        is_mask_inverted=is_mask_inverted,
        radius=kernel_radius_pixels,
        histogramBins={"Bit8": 0, "Bit10": 1, "Bit12": 2}[histogram_bins_value],
        slopeLimit=slope_limit_value,
        amount=equalization_blend_amount,
        circularKernel=is_circular_kernel_enabled,
    )


PIXINSIGHT_LOCAL_HISTOGRAM_EQUALIZATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightLocalHistogramEqualization",
    title={"en": "PixInsight Local Histogram Equalization", "zh": "PixInsight 局部直方图均衡"},
    category={"en": "Detail", "zh": "细节"},
    description={"en": "Enhance local contrast on a selected spatial scale.", "zh": "根据空间尺度增强局部对比度。"},
    search_aliases=["LocalHistogramEqualization", "LHE"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("radius", "Radius", "半径", 64, 16, 512, 1),
        create_process_control("histogram_bins", "Histogram bins", "直方图精度", "Bit8", choice_option_values=("Bit8", "Bit10", "Bit12")),
        create_process_control("slope_limit", "Contrast limit", "对比度上限", 2.0, 1, 64, 0.1),
        create_process_control("amount", "Amount", "强度", 1.0, 0, 1, 0.01),
        create_process_control("circular_kernel", "Circular kernel", "圆形核", True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_local_histogram_equalization_node,
)
