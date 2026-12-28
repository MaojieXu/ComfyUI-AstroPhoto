"""Adjust four wavelet scales and reconstruct the image."""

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

WAVELET_KERNEL_NAME_PARAMETER = NodeParameterFactory.create_choice_parameter(
    id="kernel",
    title={"en": "Kernel", "zh": "小波核"},
    description={"en": "Choose a B-spline or linear wavelet basis.", "zh": "选择 B 样条或线性小波。"},
    default="bspline",
    options=("bspline", "linear"),
)

WAVELET_LAYER_ONE_WEIGHT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="layer1",
    title={"en": "Layer 1", "zh": "第 1 层"},
    description={"en": "Change this layer contribution. One preserves its strength.", "zh": "1 保持原强度，降低可削弱该层。"},
    default=1.0,
    min=0,
    max=5,
    step=0.01,
)

WAVELET_LAYER_TWO_WEIGHT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="layer2",
    title={"en": "Layer 2", "zh": "第 2 层"},
    description={"en": "Change this layer contribution. One preserves its strength.", "zh": "1 保持原强度，降低可削弱该层。"},
    default=1.0,
    min=0,
    max=5,
    step=0.01,
)

WAVELET_LAYER_THREE_WEIGHT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="layer3",
    title={"en": "Layer 3", "zh": "第 3 层"},
    description={"en": "Change this layer contribution. One preserves its strength.", "zh": "1 保持原强度，降低可削弱该层。"},
    default=1.0,
    min=0,
    max=5,
    step=0.01,
)

WAVELET_LAYER_FOUR_WEIGHT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="layer4",
    title={"en": "Layer 4", "zh": "第 4 层"},
    description={"en": "Change this layer contribution. One preserves its strength.", "zh": "1 保持原强度，降低可削弱该层。"},
    default=1.0,
    min=0,
    max=5,
    step=0.01,
)


def run_siril_wavelet_detail_node(
    siril_frame_adapter: SirilFrameAdapter,
    wavelet_kernel_name: Annotated[str, "kernel"],
    wavelet_layer_one_weight: Annotated[float, "layer1"],
    wavelet_layer_two_weight: Annotated[float, "layer2"],
    wavelet_layer_three_weight: Annotated[float, "layer3"],
    wavelet_layer_four_weight: Annotated[float, "layer4"],
) -> None:
    """Build the Siril commands for wavelet detail.

    Args:
        siril_frame_adapter: Commands for the current operation.
        wavelet_kernel_name: Kernel.
        wavelet_layer_one_weight: Layer 1.
        wavelet_layer_two_weight: Layer 2.
        wavelet_layer_three_weight: Layer 3.
        wavelet_layer_four_weight: Layer 4.
    """
    siril_frame_adapter.run_frame_command("wavelet", 4, 2 if wavelet_kernel_name == "bspline" else 1)
    siril_frame_adapter.run_frame_command(
        "wrecons", wavelet_layer_one_weight, wavelet_layer_two_weight, wavelet_layer_three_weight, wavelet_layer_four_weight
    )


SIRIL_WAVELET_DETAIL_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilWaveletDetail",
    title={"en": "Siril Wavelet Detail", "zh": "Siril 小波细节调整"},
    category={"en": "Wavelets and Frequency", "zh": "小波与频域"},
    description={"en": "Adjust four wavelet scales and reconstruct the image.", "zh": "分别调整四层小波权重并重建图像。"},
    search_aliases=["wavelet", "wrecons"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Wavelet Detail source (Input Image).", "zh": "小波细节调整的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Wavelet Detail result (Output Image).", "zh": "小波细节调整的输出图像。"},
        ),
    },
    parameters=(
        WAVELET_KERNEL_NAME_PARAMETER,
        WAVELET_LAYER_ONE_WEIGHT_PARAMETER,
        WAVELET_LAYER_TWO_WEIGHT_PARAMETER,
        WAVELET_LAYER_THREE_WEIGHT_PARAMETER,
        WAVELET_LAYER_FOUR_WEIGHT_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_wavelet_detail_node,
)
