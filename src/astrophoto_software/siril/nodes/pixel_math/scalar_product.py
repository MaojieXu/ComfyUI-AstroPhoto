"""Multiply every pixel by a constant."""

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

PIXEL_SCALE_FACTOR_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="factor",
    title={"en": "Multiplier", "zh": "乘数"},
    description={"en": "Values above one amplify the signal.", "zh": "大于 1 时增强信号。"},
    default=1.2,
)


def run_siril_scalar_product_node(
    siril_frame_adapter: SirilFrameAdapter,
    pixel_scale_factor: Annotated[float, "factor"],
) -> None:
    """Build the Siril commands for scalar multiply.

    Args:
        siril_frame_adapter: Commands for the current operation.
        pixel_scale_factor: Multiplier.
    """
    siril_frame_adapter.run_frame_command("fmul", pixel_scale_factor)


SIRIL_SCALAR_PRODUCT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilScalarProduct",
    title={"en": "Siril Scalar Multiply", "zh": "Siril 标量乘法"},
    category={"en": "Pixel Math", "zh": "像素数学"},
    description={"en": "Multiply every pixel by a constant.", "zh": "每个像素乘以固定系数。"},
    search_aliases=["fmul"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Scalar Multiply source (Input Image).", "zh": "标量乘法的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Scalar Multiply result (Output Image).", "zh": "标量乘法的输出图像。"},
        ),
    },
    parameters=(PIXEL_SCALE_FACTOR_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_scalar_product_node,
)
