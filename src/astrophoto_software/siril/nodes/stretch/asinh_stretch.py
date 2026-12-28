"""Reveal faint details with an arcsinh curve."""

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
    id="stretch",
    title={"en": "Stretch", "zh": "拉伸强度"},
    description={"en": "Increase for fainter signal.", "zh": "调大以增强暗部。"},
    default=10.0,
    min=1,
    max=1000,
    step=0.1,
)

BLACK_POINT_OFFSET_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="offset",
    title={"en": "Black point", "zh": "黑场偏移"},
    description={"en": "Keep low to preserve faint edges.", "zh": "保持较低以保留微弱边缘。"},
    default=0.0,
    min=0,
    max=1,
    step=0.001,
)

USE_HUMAN_LUMINANCE_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="human",
    title={"en": "Perceptual luminance", "zh": "感知亮度"},
    description={"en": "Use human vision weights for luminance.", "zh": "按人眼感知权重计算亮度。"},
    default=False,
)

HIGHLIGHT_CLIP_MODE_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="clipmode",
    title={"en": "Highlight handling", "zh": "高光处理"},
    description={"en": "Choose how to handle highlights above the display range.", "zh": "选择如何处理超出显示范围的高光。"},
    default="rgbblend",
    options=("rgbblend", "clip", "rescale", "globalrescale"),
)


def run_siril_asinh_stretch_node(
    siril_frame_adapter: SirilFrameAdapter,
    stretch_strength_value: Annotated[float, "stretch"],
    black_point_offset: Annotated[float, "offset"],
    use_human_luminance: Annotated[bool, "human"],
    highlight_clip_mode: Annotated[str, "clipmode"],
) -> None:
    """Build the Siril commands for asinh stretch.

    Args:
        siril_frame_adapter: Commands for the current operation.
        stretch_strength_value: Stretch.
        black_point_offset: Black point.
        use_human_luminance: Perceptual luminance.
        highlight_clip_mode: Highlight handling.
    """
    siril_frame_adapter.run_frame_command(
        "asinh",
        "-human" if use_human_luminance else None,
        stretch_strength_value,
        black_point_offset,
        f"-clipmode={highlight_clip_mode}",
    )


SIRIL_ASINH_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilAsinhStretch",
    title={"en": "Siril Asinh Stretch", "zh": "Siril 反双曲正弦拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Reveal faint details with an arcsinh curve.", "zh": "通过反双曲正弦曲线提亮微弱结构。"},
    search_aliases=["asinh"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Asinh Stretch source (Input Image).", "zh": "反双曲正弦拉伸的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Asinh Stretch result (Output Image).", "zh": "反双曲正弦拉伸的输出图像。"},
        ),
    },
    parameters=(
        STRETCH_STRENGTH_VALUE_PARAMETER,
        BLACK_POINT_OFFSET_PARAMETER,
        USE_HUMAN_LUMINANCE_PARAMETER,
        HIGHLIGHT_CLIP_MODE_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_asinh_stretch_node,
)
