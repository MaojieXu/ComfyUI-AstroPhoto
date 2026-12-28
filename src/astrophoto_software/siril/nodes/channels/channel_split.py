"""Separate three color components in the selected color space."""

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

COLOR_SPACE_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="space",
    title={"en": "Color space", "zh": "颜色空间"},
    description={"en": "Return three planes in the selected color space order.", "zh": "三个输出按所选空间的通道顺序排列。"},
    default="RGB",
    options=("RGB", "HSL", "HSV", "Lab"),
)


def run_siril_channel_split_node(
    siril_frame_adapter: SirilFrameAdapter,
    color_space_name: Annotated[str, "space"],
) -> None:
    """Build the Siril commands for channel separation.

    Args:
        siril_frame_adapter: Commands for the current operation.
        color_space_name: Color space.
    """
    siril_frame_adapter.run_frame_command(
        "split", "first.fit", "second.fit", "third.fit", None if color_space_name == "RGB" else f"-{color_space_name.lower()}"
    )


SIRIL_CHANNEL_SPLIT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilChannelSplit",
    title={"en": "Siril Channel Separation", "zh": "Siril 颜色通道分离"},
    category={"en": "Channels", "zh": "通道处理"},
    description={
        "en": "Separate three color components in the selected color space.",
        "zh": "按 RGB、HSL、HSV 或 Lab 顺序输出三个分量。",
    },
    search_aliases=["split"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Channel Separation source (Input Image).", "zh": "颜色通道分离的输入图像。"},
        ),
    },
    outputs={
        "first": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "First Path", "zh": "第一通道路径"},
            port_description_text={"en": "Channel Separation result (First).", "zh": "颜色通道分离的第一通道。"},
        ),
        "second": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Second Path", "zh": "第二通道路径"},
            port_description_text={"en": "Channel Separation result (Second).", "zh": "颜色通道分离的第二通道。"},
        ),
        "third": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Third Path", "zh": "第三通道路径"},
            port_description_text={"en": "Channel Separation result (Third).", "zh": "颜色通道分离的第三通道。"},
        ),
    },
    parameters=(COLOR_SPACE_NAME_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_channel_split_node,
)
