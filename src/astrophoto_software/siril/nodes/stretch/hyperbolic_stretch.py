"""Focus a nonlinear stretch around a chosen brightness."""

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

STRETCH_STRENGTH_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="strength",
    title={"en": "Stretch strength", "zh": "拉伸强度"},
    description={"en": "Increase gradually to reveal faint signal.", "zh": "逐步调高以显现微弱信号。"},
    default=2.0,
    min=0,
    max=10,
    step=0.01,
)

STRETCH_FOCUS_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="focus",
    title={"en": "Local intensity", "zh": "局部强度"},
    description={"en": "Change the concentration near the symmetry point.", "zh": "控制拉伸在对称点附近的集中程度。"},
    default=0.0,
    min=-5,
    max=15,
    step=0.01,
)

SHADOW_PROTECTION_POINT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="shadows",
    title={"en": "Shadow protection", "zh": "暗部保护"},
    description={"en": "Keep below the symmetry point.", "zh": "保持低于或等于对称点，保护低亮度区域。"},
    default=0.0,
    min=0,
    max=1,
    step=0.001,
)

STRETCH_SYMMETRY_POINT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="symmetry",
    title={"en": "Symmetry point", "zh": "对称点"},
    description={
        "en": "Position the strongest change between the protection points.",
        "zh": "在暗部和高光保护点之间选择重点增强的亮度。",
    },
    default=0.0,
    min=0,
    max=1,
    step=0.001,
)

HIGHLIGHT_PROTECTION_POINT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="highlights",
    title={"en": "Highlight protection", "zh": "高光保护"},
    description={"en": "Lower to protect bright stars.", "zh": "调低以保护亮星，不能低于对称点。"},
    default=1.0,
    min=0,
    max=1,
    step=0.001,
)

HIGHLIGHT_CLIP_MODE_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="clipmode",
    title={"en": "Highlight handling", "zh": "高光处理"},
    description={"en": "Choose how to handle highlights above the display range.", "zh": "选择如何处理超出显示范围的高光。"},
    default="rgbblend",
    options=("rgbblend", "clip", "rescale", "globalrescale"),
)

LUMINANCE_MODE_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="mode",
    title={"en": "Color mode", "zh": "颜色模式"},
    description={"en": "Choose how to combine RGB brightness.", "zh": "选择亮度加权、分通道或饱和度模式。"},
    default="default",
    options=("default", "human", "even", "independent", "sat"),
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


def run_siril_hyperbolic_stretch_node(
    siril_frame_adapter: SirilFrameAdapter,
    stretch_strength_value: Annotated[float, "strength"],
    stretch_focus_value: Annotated[float, "focus"],
    shadow_protection_point: Annotated[float, "shadows"],
    stretch_symmetry_point: Annotated[float, "symmetry"],
    highlight_protection_point: Annotated[float, "highlights"],
    highlight_clip_mode: Annotated[str, "clipmode"],
    luminance_mode_name: Annotated[str, "mode"],
    selected_color_channels: Annotated[str, "channels"],
    is_inverse_transform: Annotated[bool, "inverse"],
) -> None:
    """Build the Siril commands for generalized hyperbolic stretch.

    Args:
        siril_frame_adapter: Commands for the current operation.
        stretch_strength_value: Stretch strength.
        stretch_focus_value: Local intensity.
        shadow_protection_point: Shadow protection.
        stretch_symmetry_point: Symmetry point.
        highlight_protection_point: Highlight protection.
        highlight_clip_mode: Highlight handling.
        luminance_mode_name: Color mode.
        selected_color_channels: Channels.
        is_inverse_transform: Inverse.
    """
    if not shadow_protection_point <= stretch_symmetry_point <= highlight_protection_point:
        raise ValueError("Symmetry point must be inside the protection interval")
    if luminance_mode_name == "sat" and selected_color_channels != "RGB":
        raise ValueError("Saturation requires all channels")
    siril_frame_adapter.run_frame_command(
        "invght" if is_inverse_transform else "ght",
        f"-D={stretch_strength_value}",
        f"-B={stretch_focus_value}",
        f"-LP={shadow_protection_point}",
        f"-SP={stretch_symmetry_point}",
        f"-HP={highlight_protection_point}",
        f"-clipmode={highlight_clip_mode}",
        None if luminance_mode_name == "default" else f"-{luminance_mode_name}",
        None if selected_color_channels == "RGB" else selected_color_channels,
    )


SIRIL_HYPERBOLIC_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilHyperbolicStretch",
    title={"en": "Siril Generalized Hyperbolic Stretch", "zh": "Siril 广义双曲拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Focus a nonlinear stretch around a chosen brightness.", "zh": "围绕指定亮度拉伸，分别保护暗部和高光。"},
    search_aliases=["ght", "invght"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={
                "en": "Generalized Hyperbolic Stretch source (Input Image).",
                "zh": "广义双曲拉伸的输入图像。",
            },
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={
                "en": "Generalized Hyperbolic Stretch result (Output Image).",
                "zh": "广义双曲拉伸的输出图像。",
            },
        ),
    },
    parameters=(
        STRETCH_STRENGTH_VALUE_PARAMETER,
        STRETCH_FOCUS_VALUE_PARAMETER,
        SHADOW_PROTECTION_POINT_PARAMETER,
        STRETCH_SYMMETRY_POINT_PARAMETER,
        HIGHLIGHT_PROTECTION_POINT_PARAMETER,
        HIGHLIGHT_CLIP_MODE_PARAMETER,
        LUMINANCE_MODE_NAME_PARAMETER,
        SELECTED_COLOR_CHANNELS_PARAMETER,
        IS_INVERSE_TRANSFORM_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_hyperbolic_stretch_node,
)
