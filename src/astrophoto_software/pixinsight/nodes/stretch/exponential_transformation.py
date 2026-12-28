"""Enhance faint structures with a native exponential transform."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_exponential_transformation_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    function_type_value: Annotated[str, "function_type"],
    exponential_order_value: Annotated[float, "order"],
    smoothing_sigma_value: Annotated[float, "sigma"],
    is_use_lightness_mask_enabled: Annotated[bool, "use_lightness_mask"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind ExponentialTransformation parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        function_type_value: Function.
        exponential_order_value: Order.
        smoothing_sigma_value: Smoothing sigma.
        is_use_lightness_mask_enabled: Lightness mask.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "ExponentialTransformation",
        is_mask_inverted=is_mask_inverted,
        functionType={"PIP": 0, "SMI": 1}[function_type_value],
        order=exponential_order_value,
        sigma=smoothing_sigma_value,
        useLightnessMask=is_use_lightness_mask_enabled,
    )


PIXINSIGHT_EXPONENTIAL_TRANSFORMATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightExponentialTransformation",
    title={"en": "PixInsight Exponential Transformation", "zh": "PixInsight 指数变换"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Enhance faint structures with a native exponential transform.", "zh": "通过原生指数变换增强暗弱结构。"},
    search_aliases=["ExponentialTransformation"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("function_type", "Function", "变换函数", "PIP", choice_option_values=("PIP", "SMI")),
        create_process_control("order", "Order", "阶数", 1.0, 0.1, 6, 0.1),
        create_process_control("sigma", "Smoothing sigma", "平滑半径", 0.0, 0, 100, 0.1),
        create_process_control("use_lightness_mask", "Lightness mask", "亮度蒙版", True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_exponential_transformation_node,
)
