"""Smooth with an elliptical parametric kernel."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_convolution_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    kernel_sigma_value: Annotated[float, "sigma"],
    kernel_shape_value: Annotated[float, "shape"],
    aspect_ratio_value: Annotated[float, "aspect_ratio"],
    rotation_angle_value: Annotated[float, "rotation_angle"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind Convolution parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        kernel_sigma_value: Sigma.
        kernel_shape_value: Shape.
        aspect_ratio_value: Aspect ratio.
        rotation_angle_value: Rotation.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "Convolution",
        is_mask_inverted=is_mask_inverted,
        sigma=kernel_sigma_value,
        shape=kernel_shape_value,
        aspectRatio=aspect_ratio_value,
        rotationAngle=rotation_angle_value,
    )


PIXINSIGHT_CONVOLUTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightConvolution",
    title={"en": "PixInsight Convolution", "zh": "PixInsight 卷积"},
    category={"en": "Detail", "zh": "细节"},
    description={"en": "Smooth with an elliptical parametric kernel.", "zh": "使用参数化椭圆卷积核平滑图像。"},
    search_aliases=["Convolution"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("sigma", "Sigma", "标准差", 2.0, 0.1, 100, 0.1),
        create_process_control("shape", "Shape", "形状", 2.0, 0.25, 6, 0.01),
        create_process_control("aspect_ratio", "Aspect ratio", "轴比", 1.0, 0.01, 1, 0.01),
        create_process_control("rotation_angle", "Rotation", "旋转角度", 0.0, 0, 180, 0.1),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_convolution_node,
)
