"""Apply addition with the second image as the right operand."""

from astrophoto.nodes import (
    IMAGE_PATH_TYPE,
    BatchExecutionPolicy,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePreviewPolicy,
    create_frame_definition,
)

from ...adapter.driver import SirilFrameAdapter


def run_siril_image_addition_node(
    siril_frame_adapter: SirilFrameAdapter,
) -> None:
    """Build the Siril commands for image add.

    Args:
        siril_frame_adapter: Commands for the current operation.

    """
    siril_frame_adapter.run_frame_command("iadd", "operand.fit")


SIRIL_IMAGE_ADDITION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilImageAddition",
    title={"en": "Siril Image Add", "zh": "Siril 图像加法"},
    category={"en": "Pixel Math", "zh": "像素数学"},
    description={
        "en": "Apply addition with the second image as the right operand.",
        "zh": "两张同尺寸图像逐像素进行加法，第二张为右操作数。",
    },
    search_aliases=["iadd"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Image Add source (Input Image).", "zh": "图像加法的输入图像。"},
        ),
        "operand": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Operand Path", "zh": "运算图像路径"},
            port_description_text={"en": "Image Add source (Operand).", "zh": "图像加法的运算图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Image Add result (Output Image).", "zh": "图像加法的输出图像。"},
        ),
    },
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_image_addition_node,
)
