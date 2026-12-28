"""Shift the black point linearly."""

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
    id="blackpoint",
    title={"en": "Black point", "zh": "黑场"},
    description={"en": "Higher values remove more shadows.", "zh": "调高将截去更多暗部。"},
    default=0.01,
    min=-1,
    max=0.999,
    step=0.001,
)

IS_SATURATION_ONLY_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="saturation",
    title={"en": "Saturation only", "zh": "仅饱和度"},
    description={"en": "Apply to the saturation channel of RGB data.", "zh": "仅对 RGB 图像的饱和度通道应用。"},
    default=False,
)

HIGHLIGHT_CLIP_MODE_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="clipmode",
    title={"en": "Highlight handling", "zh": "高光处理"},
    description={"en": "Choose how to handle highlights above the display range.", "zh": "选择如何处理超出显示范围的高光。"},
    default="rgbblend",
    options=("rgbblend", "clip", "rescale", "globalrescale"),
)

SELECTED_COLOR_CHANNELS_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="channels",
    title={"en": "Channels", "zh": "通道"},
    description={"en": "Use RGB for all channels or grayscale.", "zh": "RGB 处理所有通道，灰度图也选此项。"},
    default="RGB",
    options=("RGB", "R", "G", "B", "RG", "RB", "GB"),
)


def run_siril_linear_stretch_node(
    siril_frame_adapter: SirilFrameAdapter,
    black_point_value: Annotated[float, "blackpoint"],
    is_saturation_only: Annotated[bool, "saturation"],
    highlight_clip_mode: Annotated[str, "clipmode"],
    selected_color_channels: Annotated[str, "channels"],
) -> None:
    """Build the Siril commands for linear stretch.

    Args:
        siril_frame_adapter: Commands for the current operation.
        black_point_value: Black point.
        is_saturation_only: Saturation only.
        highlight_clip_mode: Highlight handling.
        selected_color_channels: Channels.
    """
    if is_saturation_only and selected_color_channels != "RGB":
        raise ValueError("Saturation requires all channels")
    siril_frame_adapter.run_frame_command(
        "linstretch",
        f"-BP={black_point_value}",
        "-sat" if is_saturation_only else None,
        f"-clipmode={highlight_clip_mode}",
        None if selected_color_channels == "RGB" else selected_color_channels,
    )


SIRIL_LINEAR_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilLinearStretch",
    title={"en": "Siril Linear Stretch", "zh": "Siril 线性拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Shift the black point linearly.", "zh": "线性调整黑场，可单独处理饱和度。"},
    search_aliases=["linstretch"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Linear Stretch source (Input Image).", "zh": "线性拉伸的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Linear Stretch result (Output Image).", "zh": "线性拉伸的输出图像。"},
        ),
    },
    parameters=(
        BLACK_POINT_VALUE_PARAMETER,
        IS_SATURATION_ONLY_PARAMETER,
        HIGHLIGHT_CLIP_MODE_PARAMETER,
        SELECTED_COLOR_CHANNELS_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_linear_stretch_node,
)
