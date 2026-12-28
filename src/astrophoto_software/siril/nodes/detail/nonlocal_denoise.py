"""Reduce noise using Siril nonlocal Bayesian estimation."""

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

FILTER_BLEND_WEIGHT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="modulation",
    title={"en": "Strength", "zh": "处理强度"},
    description={"en": "Lower to keep more of the original image.", "zh": "调低以保留更多原始图像。"},
    default=1.0,
    min=0,
    max=1,
    step=0.01,
)

USE_COSMETIC_CORRECTION_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="cosmetic",
    title={"en": "Cosmetic correction", "zh": "先修复坏点"},
    description={"en": "Disable if defective pixels have already been corrected.", "zh": "已做坏点校正时可关闭。"},
    default=True,
)

DENOISE_METHOD_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="mode",
    title={"en": "Method", "zh": "增强方式"},
    description={
        "en": "Use the native default or select a specialized denoising method.",
        "zh": "选择一种处理方法，默认使用原生降噪。",
    },
    default="default",
    options=("default", "vst", "da3d", "sos"),
)

DENOISE_ITERATION_COUNT_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="iterations",
    title={"en": "SOS iterations", "zh": "SOS 迭代次数"},
    description={"en": "Set the number of iterations in SOS mode only.", "zh": "仅 SOS 模式使用。"},
    default=1,
    min=1,
    max=10,
    step=1,
)

USE_INDEPENDENT_CHANNELS_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="independent",
    title={"en": "Independent channels", "zh": "独立通道"},
    description={"en": "Process each RGB channel independently.", "zh": "开启后分别处理彩色通道。"},
    default=False,
)


def run_siril_nonlocal_denoise_node(
    siril_frame_adapter: SirilFrameAdapter,
    filter_blend_weight: Annotated[float, "modulation"],
    use_cosmetic_correction: Annotated[bool, "cosmetic"],
    denoise_method_name: Annotated[str, "mode"],
    denoise_iteration_count: Annotated[int, "iterations"],
    use_independent_channels: Annotated[bool, "independent"],
) -> None:
    """Build the Siril commands for nonlocal bayesian denoise.

    Args:
        siril_frame_adapter: Commands for the current operation.
        filter_blend_weight: Strength.
        use_cosmetic_correction: Cosmetic correction.
        denoise_method_name: Method.
        denoise_iteration_count: SOS iterations.
        use_independent_channels: Independent channels.
    """
    siril_frame_adapter.run_frame_command(
        "denoise",
        None if use_cosmetic_correction else "-nocosmetic",
        f"-mod={filter_blend_weight}",
        f"-sos={denoise_iteration_count}"
        if denoise_method_name == "sos"
        else None
        if denoise_method_name == "default"
        else f"-{denoise_method_name}",
        "-indep" if use_independent_channels else None,
    )


SIRIL_NONLOCAL_DENOISE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilNonlocalDenoise",
    title={"en": "Siril Nonlocal Bayesian Denoise", "zh": "Siril 非局部贝叶斯降噪"},
    category={"en": "Detail", "zh": "降噪与细节"},
    description={"en": "Reduce noise using Siril nonlocal Bayesian estimation.", "zh": "利用非局部贝叶斯估计降低图像噪声。"},
    search_aliases=["denoise"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Nonlocal Bayesian Denoise source (Input Image).", "zh": "非局部贝叶斯降噪的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={
                "en": "Nonlocal Bayesian Denoise result (Output Image).",
                "zh": "非局部贝叶斯降噪的输出图像。",
            },
        ),
    },
    parameters=(
        FILTER_BLEND_WEIGHT_PARAMETER,
        USE_COSMETIC_CORRECTION_PARAMETER,
        DENOISE_METHOD_NAME_PARAMETER,
        DENOISE_ITERATION_COUNT_PARAMETER,
        USE_INDEPENDENT_CHANNELS_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_nonlocal_denoise_node,
)
