"""Rotate the image around its center."""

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

ROTATION_ANGLE_DEGREES_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="angle",
    title={"en": "Angle", "zh": "角度"},
    description={"en": "Change the sign to reverse rotation.", "zh": "正负值分别向相反方向旋转。"},
    default=90.0,
    min=-360,
    max=360,
    step=0.1,
)

KEEP_FULL_FRAME_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="expand",
    title={"en": "Expand canvas", "zh": "扩展画布"},
    description={"en": "Keep pixels outside the original bounds after rotation.", "zh": "保留旋转后超出边界的内容。"},
    default=True,
)


def run_siril_rotation_node(
    siril_frame_adapter: SirilFrameAdapter,
    rotation_angle_degrees: Annotated[float, "angle"],
    keep_full_frame: Annotated[bool, "expand"],
) -> None:
    """Build the Siril commands for rotate.

    Args:
        siril_frame_adapter: Commands for the current operation.
        rotation_angle_degrees: Angle.
        keep_full_frame: Expand canvas.
    """
    if abs(rotation_angle_degrees) == 180:
        siril_frame_adapter.run_frame_command("rotatePi")
    else:
        siril_frame_adapter.run_frame_command("rotate", rotation_angle_degrees, "-nocrop" if keep_full_frame else None)


SIRIL_ROTATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilRotation",
    title={"en": "Siril Rotate", "zh": "Siril 图像旋转"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Rotate the image around its center.", "zh": "围绕图像中心旋转。"},
    search_aliases=["rotate", "rotatePi"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Rotate source (Input Image).", "zh": "图像旋转的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Rotate result (Output Image).", "zh": "图像旋转的输出图像。"},
        ),
    },
    parameters=(
        ROTATION_ANGLE_DEGREES_PARAMETER,
        KEEP_FULL_FRAME_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_rotation_node,
)
