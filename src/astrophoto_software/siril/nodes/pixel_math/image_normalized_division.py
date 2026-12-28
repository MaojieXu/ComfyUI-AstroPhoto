"""Apply normalized division with the second image as the right operand."""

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

DIVISION_SCALE_FACTOR_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="scalar",
    title={"en": "Scale", "zh": "结果倍数"},
    description={"en": "Multiply the quotient by this factor.", "zh": "乘到除法结果上。"},
    default=1.0,
)


def run_siril_image_normalized_division_node(
    siril_frame_adapter: SirilFrameAdapter,
    division_scale_factor: Annotated[float, "scalar"],
) -> None:
    """Build the Siril commands for image scaled division.

    Args:
        siril_frame_adapter: Commands for the current operation.
        division_scale_factor: Scale.
    """
    siril_frame_adapter.run_frame_command("fdiv", "operand.fit", division_scale_factor)


SIRIL_IMAGE_NORMALIZED_DIVISION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilImageNormalizedDivision",
    title={"en": "Siril Image Scaled Division", "zh": "Siril 图像归一化除法"},
    category={"en": "Pixel Math", "zh": "像素数学"},
    description={
        "en": "Apply normalized division with the second image as the right operand.",
        "zh": "两张同尺寸图像逐像素进行归一化除法，第二张为右操作数。",
    },
    search_aliases=["fdiv"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Image Scaled Division source (Input Image).", "zh": "图像归一化除法的输入图像。"},
        ),
        "operand": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Operand Path", "zh": "运算图像路径"},
            port_description_text={"en": "Image Scaled Division source (Operand).", "zh": "图像归一化除法的运算图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Image Scaled Division result (Output Image).", "zh": "图像归一化除法的输出图像。"},
        ),
    },
    parameters=(DIVISION_SCALE_FACTOR_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_image_normalized_division_node,
)
