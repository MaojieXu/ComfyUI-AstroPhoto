"""Reduce an unwanted green cast while preserving lightness."""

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

IS_LIGHTNESS_PRESERVED_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="preserve_lightness",
    title={"en": "Preserve lightness", "zh": "保留亮度"},
    description={"en": "Preserve lightness while reducing green.", "zh": "开启后减少亮度变化。"},
    default=True,
)

GREEN_PROTECTION_MODE_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="protection",
    title={"en": "Protection", "zh": "保护模式"},
    description={
        "en": "Neutral modes suppress green directly. Mask modes also use Amount.",
        "zh": "前两项中和绿色，后两项按遮罩强度抑制。",
    },
    default="average_neutral",
    options=("average_neutral", "maximum_neutral", "maximum_mask", "additive_mask"),
)

GREEN_REDUCTION_AMOUNT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="amount",
    title={"en": "Amount", "zh": "抑制强度"},
    description={"en": "Set suppression strength for mask modes only.", "zh": "仅遮罩模式生效。"},
    default=1.0,
    min=0,
    max=1,
    step=0.01,
)


def run_siril_remove_green_noise_node(
    siril_frame_adapter: SirilFrameAdapter,
    is_lightness_preserved: Annotated[bool, "preserve_lightness"],
    green_protection_mode: Annotated[str, "protection"],
    green_reduction_amount: Annotated[float, "amount"],
) -> None:
    """Build the Siril commands for remove green noise.

    Args:
        siril_frame_adapter: Commands for the current operation.
        is_lightness_preserved: Preserve lightness.
        green_protection_mode: Protection.
        green_reduction_amount: Amount.
    """
    protection_mode_index = ("average_neutral", "maximum_neutral", "maximum_mask", "additive_mask").index(green_protection_mode)
    siril_frame_adapter.run_frame_command(
        "rmgreen",
        "-nopreserve" if not is_lightness_preserved else None,
        protection_mode_index,
        green_reduction_amount if protection_mode_index >= 2 else None,
    )


SIRIL_REMOVE_GREEN_NOISE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilRemoveGreenNoise",
    title={"en": "Siril Remove Green Noise", "zh": "Siril 去除绿色噪声"},
    category={"en": "Color", "zh": "色彩"},
    description={
        "en": "Reduce an unwanted green cast while preserving lightness.",
        "zh": "减弱绿色偏色，适合校色后的 RGB 图像。",
    },
    search_aliases=["rmgreen"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Remove Green Noise source (Input Image).", "zh": "去除绿色噪声的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Remove Green Noise result (Output Image).", "zh": "去除绿色噪声的输出图像。"},
        ),
    },
    parameters=(
        IS_LIGHTNESS_PRESERVED_PARAMETER,
        GREEN_PROTECTION_MODE_PARAMETER,
        GREEN_REDUCTION_AMOUNT_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_remove_green_noise_node,
)
