"""Reflect the image across the selected axis."""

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

REFLECTION_AXIS_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="axis",
    title={"en": "Axis", "zh": "镜像轴"},
    description={"en": "Mirror vertically about X or horizontally about Y.", "zh": "沿 X 轴上下翻转，沿 Y 轴左右翻转。"},
    default="X",
    options=("X", "Y"),
)


def run_siril_reflection_node(
    siril_frame_adapter: SirilFrameAdapter,
    reflection_axis_name: Annotated[str, "axis"],
) -> None:
    """Build the Siril commands for flip.

    Args:
        siril_frame_adapter: Commands for the current operation.
        reflection_axis_name: Axis.
    """
    siril_frame_adapter.run_frame_command("mirrorx" if reflection_axis_name == "X" else "mirrory")


SIRIL_REFLECTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilReflection",
    title={"en": "Siril Flip", "zh": "Siril 图像翻转"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Reflect the image across the selected axis.", "zh": "沿所选坐标轴镜像翻转。"},
    search_aliases=["mirrorx", "mirrory"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Flip source (Input Image).", "zh": "图像翻转的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Flip result (Output Image).", "zh": "图像翻转的输出图像。"},
        ),
    },
    parameters=(REFLECTION_AXIS_NAME_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_reflection_node,
)
