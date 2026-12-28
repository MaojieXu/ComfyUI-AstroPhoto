"""Match intensities to a reference image within a selected interval."""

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

LOWER_REFERENCE_LEVEL_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="low",
    title={"en": "Low", "zh": "参考下限"},
    description={"en": "Exclude reference pixels below this value.", "zh": "忽略低于下限的参考像素。"},
    default=0.0,
    min=0,
    max=1,
    step=0.001,
)

UPPER_REFERENCE_LEVEL_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="high",
    title={"en": "High", "zh": "参考上限"},
    description={"en": "Lower to exclude saturated stars from the fit.", "zh": "调低以排除饱和星点。"},
    default=0.92,
    min=0,
    max=1,
    step=0.001,
)


def run_siril_linear_match_node(
    siril_frame_adapter: SirilFrameAdapter,
    lower_reference_level: Annotated[float, "low"],
    upper_reference_level: Annotated[float, "high"],
) -> None:
    """Build the Siril commands for linear match.

    Args:
        siril_frame_adapter: Commands for the current operation.
        lower_reference_level: Low.
        upper_reference_level: High.
    """
    if lower_reference_level >= upper_reference_level:
        raise ValueError("Invalid reference interval")
    siril_frame_adapter.run_frame_command("linear_match", "reference.fit", lower_reference_level, upper_reference_level)


SIRIL_LINEAR_MATCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilLinearMatch",
    title={"en": "Siril Linear Match", "zh": "Siril 线性匹配"},
    category={"en": "Background", "zh": "背景处理"},
    description={
        "en": "Match intensities to a reference image within a selected interval.",
        "zh": "按参考图像指定亮度范围做线性匹配。",
    },
    search_aliases=["linear_match"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Linear Match source (Input Image).", "zh": "线性匹配的输入图像。"},
        ),
        "reference": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Reference Path", "zh": "参考图像路径"},
            port_description_text={"en": "Linear Match source (Reference).", "zh": "线性匹配的参考图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Linear Match result (Output Image).", "zh": "线性匹配的输出图像。"},
        ),
    },
    parameters=(
        LOWER_REFERENCE_LEVEL_PARAMETER,
        UPPER_REFERENCE_LEVEL_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="auto"),
    execute=run_siril_linear_match_node,
)
