"""Adjust the black point, midtones and white point."""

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

BLACK_POINT_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="low",
    title={"en": "Black point", "zh": "黑场"},
    description={"en": "Raising the black point clips shadows.", "zh": "调高会截去更多暗部细节。"},
    default=0.0,
    min=0,
    max=1,
    step=0.001,
)

MIDTONES_BALANCE_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="mid",
    title={"en": "Midtones", "zh": "中间调"},
    description={"en": "Lower below 0.5 to brighten midtones in forward mode.", "zh": "正向时低于 0.5 提亮，高于 0.5 压暗。"},
    default=0.5,
    min=0.001,
    max=0.999,
    step=0.001,
)

WHITE_POINT_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="high",
    title={"en": "White point", "zh": "白场"},
    description={"en": "Lowering the white point clips highlights.", "zh": "调低会截去更多高光细节。"},
    default=1.0,
    min=0,
    max=1,
    step=0.001,
)

SELECTED_COLOR_CHANNELS_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="channels",
    title={"en": "Channels", "zh": "通道"},
    description={"en": "Use RGB for all channels or grayscale.", "zh": "RGB 处理所有通道，灰度图也选此项。"},
    default="RGB",
    options=("RGB", "R", "G", "B", "RG", "RB", "GB"),
)

IS_INVERSE_TRANSFORM_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="inverse",
    title={"en": "Inverse", "zh": "逆变换"},
    description={
        "en": "Reverse with the same parameters. Clipped detail cannot be recovered.",
        "zh": "使用正向参数反向变换。已截断的细节无法恢复。",
    },
    default=False,
)


def run_siril_midtones_transfer_node(
    siril_frame_adapter: SirilFrameAdapter,
    black_point_value: Annotated[float, "low"],
    midtones_balance_value: Annotated[float, "mid"],
    white_point_value: Annotated[float, "high"],
    selected_color_channels: Annotated[str, "channels"],
    is_inverse_transform: Annotated[bool, "inverse"],
) -> None:
    """Build the Siril commands for midtones transfer.

    Args:
        siril_frame_adapter: Commands for the current operation.
        black_point_value: Black point.
        midtones_balance_value: Midtones.
        white_point_value: White point.
        selected_color_channels: Channels.
        is_inverse_transform: Inverse.
    """
    if black_point_value >= white_point_value:
        raise ValueError("Black point must be below white point")
    siril_frame_adapter.run_frame_command(
        "invmtf" if is_inverse_transform else "mtf",
        black_point_value,
        midtones_balance_value,
        white_point_value,
        None if selected_color_channels == "RGB" else selected_color_channels,
    )


SIRIL_MIDTONES_TRANSFER_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilMidtonesTransfer",
    title={"en": "Siril Midtones Transfer", "zh": "Siril 中间调拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Adjust the black point, midtones and white point.", "zh": "调整黑场、中间调和白场，直接改变输出像素。"},
    search_aliases=["mtf", "invmtf"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Midtones Transfer source (Input Image).", "zh": "中间调拉伸的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Midtones Transfer result (Output Image).", "zh": "中间调拉伸的输出图像。"},
        ),
    },
    parameters=(
        BLACK_POINT_VALUE_PARAMETER,
        MIDTONES_BALANCE_VALUE_PARAMETER,
        WHITE_POINT_VALUE_PARAMETER,
        SELECTED_COLOR_CHANNELS_PARAMETER,
        IS_INVERSE_TRANSFORM_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_midtones_transfer_node,
)
