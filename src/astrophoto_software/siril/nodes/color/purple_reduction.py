"""Reduce purple fringing around bright stars."""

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

USE_STAR_MASK_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="starmask",
    title={"en": "Star mask", "zh": "使用星点遮罩"},
    description={"en": "Restrict correction to stars and their surroundings.", "zh": "仅在星点附近处理。"},
    default=True,
)

BLUE_REDUCTION_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="blue",
    title={"en": "Blue reduction", "zh": "蓝色抑制"},
    description={"en": "Increase gradually to protect blue stars.", "zh": "逐步调高，避免损伤蓝色星点。"},
    default=0.14,
    min=0,
    max=1,
    step=0.01,
)

PURPLE_THRESHOLD_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="threshold",
    title={"en": "Threshold", "zh": "阈值"},
    description={
        "en": "Adjust the mask extent or minimum brightness when masking is off.",
        "zh": "遮罩模式调整范围，否则限定最低亮度。",
    },
    default=0.5,
    min=0,
    max=1,
    step=0.01,
)


def run_siril_purple_reduction_node(
    siril_frame_adapter: SirilFrameAdapter,
    use_star_mask: Annotated[bool, "starmask"],
    blue_reduction_value: Annotated[float, "blue"],
    purple_threshold_value: Annotated[float, "threshold"],
) -> None:
    """Build the Siril commands for purple fringe reduction.

    Args:
        siril_frame_adapter: Commands for the current operation.
        use_star_mask: Star mask.
        blue_reduction_value: Blue reduction.
        purple_threshold_value: Threshold.
    """
    siril_frame_adapter.run_frame_command(
        "unpurple", "-starmask" if use_star_mask else None, f"-blue={blue_reduction_value}", f"-thresh={purple_threshold_value}"
    )


SIRIL_PURPLE_REDUCTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilPurpleReduction",
    title={"en": "Siril Purple Fringe Reduction", "zh": "Siril 去除紫边"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Reduce purple fringing around bright stars.", "zh": "减弱亮星周围的紫色光晕。"},
    search_aliases=["unpurple"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Purple Fringe Reduction source (Input Image).", "zh": "去除紫边的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Purple Fringe Reduction result (Output Image).", "zh": "去除紫边的输出图像。"},
        ),
    },
    parameters=(
        USE_STAR_MASK_PARAMETER,
        BLUE_REDUCTION_VALUE_PARAMETER,
        PURPLE_THRESHOLD_VALUE_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_purple_reduction_node,
)
