"""Estimate the stretch symmetry point from the image."""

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

SHADOW_SIGMA_OFFSET_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="shadowsclip",
    title={"en": "Shadow offset", "zh": "暗部偏移"},
    description={"en": "Offset relative to the median in sigma units.", "zh": "以标准差为单位设置相对中位数的偏移。"},
    default=-2.8,
    min=-10,
    max=10,
    step=0.1,
)

STRETCH_STRENGTH_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="strength",
    title={"en": "Stretch strength", "zh": "拉伸强度"},
    description={"en": "Increase gradually to reveal faint signal.", "zh": "逐步调高以显现微弱信号。"},
    default=2.0,
    min=0,
    max=10,
    step=0.01,
)

IS_CHANNEL_LINKED_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="linked",
    title={"en": "Linked channels", "zh": "联动通道"},
    description={"en": "Use a shared symmetry point after color calibration.", "zh": "校色后建议共用对称点。"},
    default=True,
)

STRETCH_FOCUS_VALUE_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="focus",
    title={"en": "Local intensity", "zh": "局部强度"},
    description={"en": "Change the concentration near the symmetry point.", "zh": "控制拉伸在对称点附近的集中程度。"},
    default=13.0,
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

HIGHLIGHT_PROTECTION_POINT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="highlights",
    title={"en": "Highlight protection", "zh": "高光保护"},
    description={"en": "Lower to protect bright stars.", "zh": "调低以保护亮星，不能低于对称点。"},
    default=0.7,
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


def run_siril_automatic_hyperbolic_stretch_node(
    siril_frame_adapter: SirilFrameAdapter,
    shadow_sigma_offset: Annotated[float, "shadowsclip"],
    stretch_strength_value: Annotated[float, "strength"],
    is_channel_linked: Annotated[bool, "linked"],
    stretch_focus_value: Annotated[float, "focus"],
    shadow_protection_point: Annotated[float, "shadows"],
    highlight_protection_point: Annotated[float, "highlights"],
    highlight_clip_mode: Annotated[str, "clipmode"],
) -> None:
    """Build the Siril commands for auto ghs.

    Args:
        siril_frame_adapter: Commands for the current operation.
        shadow_sigma_offset: Shadow offset.
        stretch_strength_value: Stretch strength.
        is_channel_linked: Linked channels.
        stretch_focus_value: Local intensity.
        shadow_protection_point: Shadow protection.
        highlight_protection_point: Highlight protection.
        highlight_clip_mode: Highlight handling.
    """
    if shadow_protection_point > highlight_protection_point:
        raise ValueError("Shadow protection exceeds highlight protection")
    siril_frame_adapter.run_frame_command(
        "autoghs",
        "-linked" if is_channel_linked else None,
        shadow_sigma_offset,
        stretch_strength_value,
        f"-b={stretch_focus_value}",
        f"-lp={shadow_protection_point}",
        f"-hp={highlight_protection_point}",
        f"-clipmode={highlight_clip_mode}",
    )


SIRIL_AUTOMATIC_HYPERBOLIC_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilAutomaticHyperbolicStretch",
    title={"en": "Siril Auto GHS", "zh": "Siril 自动广义双曲拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Estimate the stretch symmetry point from the image.", "zh": "根据图像统计自动确定拉伸对称点。"},
    search_aliases=["autoghs"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Auto GHS source (Input Image).", "zh": "自动广义双曲拉伸的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Auto GHS result (Output Image).", "zh": "自动广义双曲拉伸的输出图像。"},
        ),
    },
    parameters=(
        SHADOW_SIGMA_OFFSET_PARAMETER,
        STRETCH_STRENGTH_VALUE_PARAMETER,
        IS_CHANNEL_LINKED_PARAMETER,
        STRETCH_FOCUS_VALUE_PARAMETER,
        SHADOW_PROTECTION_POINT_PARAMETER,
        HIGHLIGHT_PROTECTION_POINT_PARAMETER,
        HIGHLIGHT_CLIP_MODE_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_automatic_hyperbolic_stretch_node,
)
