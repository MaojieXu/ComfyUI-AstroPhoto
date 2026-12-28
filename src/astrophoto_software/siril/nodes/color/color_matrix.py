"""Apply a 3 by 3 RGB color conversion matrix."""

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

MATRIX_COEFFICIENT_00_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m00",
    title={"en": "M00", "zh": "系数 00"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=1.0,
)

MATRIX_COEFFICIENT_01_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m01",
    title={"en": "M01", "zh": "系数 01"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=0.0,
)

MATRIX_COEFFICIENT_02_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m02",
    title={"en": "M02", "zh": "系数 02"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=0.0,
)

MATRIX_COEFFICIENT_10_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m10",
    title={"en": "M10", "zh": "系数 10"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=0.0,
)

MATRIX_COEFFICIENT_11_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m11",
    title={"en": "M11", "zh": "系数 11"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=1.0,
)

MATRIX_COEFFICIENT_12_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m12",
    title={"en": "M12", "zh": "系数 12"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=0.0,
)

MATRIX_COEFFICIENT_20_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m20",
    title={"en": "M20", "zh": "系数 20"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=0.0,
)

MATRIX_COEFFICIENT_21_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m21",
    title={"en": "M21", "zh": "系数 21"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=0.0,
)

MATRIX_COEFFICIENT_22_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="m22",
    title={"en": "M22", "zh": "系数 22"},
    description={"en": "Rows are outputs and columns are inputs.", "zh": "行代表输出通道，列代表输入通道。"},
    default=1.0,
)


def run_siril_color_matrix_node(
    siril_frame_adapter: SirilFrameAdapter,
    matrix_coefficient_00: Annotated[float, "m00"],
    matrix_coefficient_01: Annotated[float, "m01"],
    matrix_coefficient_02: Annotated[float, "m02"],
    matrix_coefficient_10: Annotated[float, "m10"],
    matrix_coefficient_11: Annotated[float, "m11"],
    matrix_coefficient_12: Annotated[float, "m12"],
    matrix_coefficient_20: Annotated[float, "m20"],
    matrix_coefficient_21: Annotated[float, "m21"],
    matrix_coefficient_22: Annotated[float, "m22"],
) -> None:
    """Build the Siril commands for color matrix.

    Args:
        siril_frame_adapter: Commands for the current operation.
        matrix_coefficient_00: M00.
        matrix_coefficient_01: M01.
        matrix_coefficient_02: M02.
        matrix_coefficient_10: M10.
        matrix_coefficient_11: M11.
        matrix_coefficient_12: M12.
        matrix_coefficient_20: M20.
        matrix_coefficient_21: M21.
        matrix_coefficient_22: M22.
    """
    siril_frame_adapter.run_frame_command(
        "ccm",
        matrix_coefficient_00,
        matrix_coefficient_01,
        matrix_coefficient_02,
        matrix_coefficient_10,
        matrix_coefficient_11,
        matrix_coefficient_12,
        matrix_coefficient_20,
        matrix_coefficient_21,
        matrix_coefficient_22,
    )


SIRIL_COLOR_MATRIX_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilColorMatrix",
    title={"en": "Siril Color Matrix", "zh": "Siril 色彩矩阵校正"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Apply a 3 by 3 RGB color conversion matrix.", "zh": "以三行三列矩阵校正 RGB 通道，默认单位矩阵。"},
    search_aliases=["ccm"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Color Matrix source (Input Image).", "zh": "色彩矩阵校正的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Color Matrix result (Output Image).", "zh": "色彩矩阵校正的输出图像。"},
        ),
    },
    parameters=(
        MATRIX_COEFFICIENT_00_PARAMETER,
        MATRIX_COEFFICIENT_01_PARAMETER,
        MATRIX_COEFFICIENT_02_PARAMETER,
        MATRIX_COEFFICIENT_10_PARAMETER,
        MATRIX_COEFFICIENT_11_PARAMETER,
        MATRIX_COEFFICIENT_12_PARAMETER,
        MATRIX_COEFFICIENT_20_PARAMETER,
        MATRIX_COEFFICIENT_21_PARAMETER,
        MATRIX_COEFFICIENT_22_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_color_matrix_node,
)
