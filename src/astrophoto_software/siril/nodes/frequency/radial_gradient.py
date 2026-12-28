"""Enhance radial and rotational features around a chosen center."""

from typing import Annotated

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter

CENTER_COLUMN_PIXELS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="x",
    title={"en": "Center X", "zh": "中心 X"},
    description={"en": "Horizontal coordinate of the target center.", "zh": "选择目标中心的横坐标。"},
    default=128,
    min=0,
    max=100000,
    step=1,
)

CENTER_ROW_PIXELS_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="y",
    title={"en": "Center Y", "zh": "中心 Y"},
    description={"en": "Vertical coordinate of the target center.", "zh": "选择目标中心的纵坐标。"},
    default=128,
    min=0,
    max=100000,
    step=1,
)

RADIAL_SHIFT_PIXELS_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="radius",
    title={"en": "Radial shift", "zh": "径向偏移"},
    description={"en": "Set the radial displacement in pixels.", "zh": "按像素设置径向位移。"},
    default=1.0,
    min=0,
    max=100,
    step=0.1,
)

ANGULAR_SHIFT_DEGREES_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="angle",
    title={"en": "Angular shift", "zh": "角度偏移"},
    description={"en": "Set angular displacement in degrees.", "zh": "设置旋转角度。"},
    default=5.0,
    min=-180,
    max=180,
    step=0.1,
)


def run_siril_radial_gradient_node(
    siril_frame_adapter: SirilFrameAdapter,
    center_column_pixels: Annotated[int, "x"],
    center_row_pixels: Annotated[int, "y"],
    radial_shift_pixels: Annotated[float, "radius"],
    angular_shift_degrees: Annotated[float, "angle"],
) -> None:
    """Build the Siril commands for radial gradient.

    Args:
        siril_frame_adapter: Commands for the current operation.
        center_column_pixels: Center X.
        center_row_pixels: Center Y.
        radial_shift_pixels: Radial shift.
        angular_shift_degrees: Angular shift.
    """
    siril_frame_adapter.run_frame_command(
        "rgradient", center_column_pixels, center_row_pixels, radial_shift_pixels, angular_shift_degrees
    )


SIRIL_RADIAL_GRADIENT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilRadialGradient",
    title={"en": "Siril Radial Gradient", "zh": "Siril 径向梯度滤波"},
    category={"en": "Wavelets and Frequency", "zh": "小波与频域"},
    description={
        "en": "Enhance radial and rotational features around a chosen center.",
        "zh": "围绕指定中心增强彗发等径向结构。",
    },
    search_aliases=["rgradient"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Radial Gradient source (Input Image).", "zh": "径向梯度滤波的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Radial Gradient result (Output Image).", "zh": "径向梯度滤波的输出图像。"},
        ),
    },
    parameters=(
        CENTER_COLUMN_PIXELS_PARAMETER,
        CENTER_ROW_PIXELS_PARAMETER,
        RADIAL_SHIFT_PIXELS_PARAMETER,
        ANGULAR_SHIFT_DEGREES_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_radial_gradient_node,
)
