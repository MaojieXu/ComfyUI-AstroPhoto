"""Compress gradients and enhance local contrast."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_gradient_hdr_compression_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    log_max_gradient_value: Annotated[float, "log_max_gradient"],
    log_min_gradient_value: Annotated[float, "log_min_gradient"],
    exp_gradient_value: Annotated[float, "exp_gradient"],
    is_b_rescale01_enabled: Annotated[bool, "b_rescale01"],
    is_b_preserve_color_enabled: Annotated[bool, "b_preserve_color"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind GradientHDRCompression parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        log_max_gradient_value: Maximum log gradient.
        log_min_gradient_value: Minimum log gradient.
        exp_gradient_value: Exponent.
        is_b_rescale01_enabled: Rescale.
        is_b_preserve_color_enabled: Preserve color.
        is_mask_inverted: Reverse the optional protection mask.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if log_min_gradient_value >= log_max_gradient_value:
        raise ValueError("Invalid GradientHDRCompression range: check logMinGradient, logMaxGradient")
    pixinsight_frame_adapter.run_view_process(
        "GradientHDRCompression",
        is_mask_inverted=is_mask_inverted,
        logMaxGradient=log_max_gradient_value,
        logMinGradient=log_min_gradient_value,
        expGradient=exp_gradient_value,
        bRescale01=is_b_rescale01_enabled,
        bPreserveColor=is_b_preserve_color_enabled,
    )


PIXINSIGHT_GRADIENT_HDR_COMPRESSION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightGradientHDRCompression",
    title={"en": "PixInsight Gradient HDR Compression", "zh": "PixInsight 梯度 HDR 压缩"},
    category={"en": "Detail", "zh": "细节"},
    description={"en": "Compress gradients and enhance local contrast.", "zh": "压缩梯度范围以增强局部对比度。"},
    search_aliases=["GradientHDRCompression"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("log_max_gradient", "Maximum log gradient", "最大对数梯度", 0.0, -10, 0, 0.1),
        create_process_control("log_min_gradient", "Minimum log gradient", "最小对数梯度", -7.0, -10, 0, 0.1),
        create_process_control("exp_gradient", "Exponent", "梯度指数", 1.0, 0.1, 1, 0.01),
        create_process_control("b_rescale01", "Rescale", "重映射到单位区间", True),
        create_process_control("b_preserve_color", "Preserve color", "保留色彩", True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_gradient_hdr_compression_node,
)
