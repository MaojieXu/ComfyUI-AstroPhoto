"""Replace zero pixels with a fixed level."""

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

REPLACEMENT_PIXEL_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="level",
    title={"en": "Level", "zh": "替换值"},
    description={"en": "Replace zero pixels with this value before division.", "zh": "指定零值像素的新值。"},
    default=1.0,
)


def run_siril_zero_replacement_node(
    siril_frame_adapter: SirilFrameAdapter,
    replacement_pixel_value: Annotated[float, "level"],
) -> None:
    """Build the Siril commands for replace zeros.

    Args:
        siril_frame_adapter: Commands for the current operation.
        replacement_pixel_value: Level.
    """
    siril_frame_adapter.run_frame_command("nozero", replacement_pixel_value)


SIRIL_ZERO_REPLACEMENT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilZeroReplacement",
    title={"en": "Siril Replace Zeros", "zh": "Siril 零值替换"},
    category={"en": "Pixel Math", "zh": "像素数学"},
    description={"en": "Replace zero pixels with a fixed level.", "zh": "把零像素替换为指定数值。"},
    search_aliases=["nozero"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Replace Zeros source (Input Image).", "zh": "零值替换的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Replace Zeros result (Output Image).", "zh": "零值替换的输出图像。"},
        ),
    },
    parameters=(REPLACEMENT_PIXEL_VALUE_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_zero_replacement_node,
)
