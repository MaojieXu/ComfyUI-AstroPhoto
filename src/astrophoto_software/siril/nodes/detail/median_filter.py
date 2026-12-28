"""Reduce isolated noise with an odd-sized median filter."""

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

MEDIAN_KERNEL_SIZE_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="size",
    title={"en": "Kernel size", "zh": "窗口大小"},
    description={"en": "Choose an odd size. Large kernels can erase small stars.", "zh": "选择奇数边长，过大将损失小星点。"},
    default=3,
    min=3,
    max=15,
    step=2,
)

FILTER_BLEND_WEIGHT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="modulation",
    title={"en": "Strength", "zh": "处理强度"},
    description={"en": "Lower to keep more of the original image.", "zh": "调低以保留更多原始图像。"},
    default=1.0,
    min=0,
    max=1,
    step=0.01,
)


def run_siril_median_filter_node(
    siril_frame_adapter: SirilFrameAdapter,
    median_kernel_size: Annotated[int, "size"],
    filter_blend_weight: Annotated[float, "modulation"],
) -> None:
    """Build the Siril commands for median filter.

    Args:
        siril_frame_adapter: Commands for the current operation.
        median_kernel_size: Kernel size.
        filter_blend_weight: Strength.
    """
    if median_kernel_size % 2 == 0:
        raise ValueError("Median filter size must be odd")
    siril_frame_adapter.run_frame_command("fmedian", median_kernel_size, filter_blend_weight)


SIRIL_MEDIAN_FILTER_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilMedianFilter",
    title={"en": "Siril Median Filter", "zh": "Siril 中值滤波"},
    category={"en": "Detail", "zh": "降噪与细节"},
    description={"en": "Reduce isolated noise with an odd-sized median filter.", "zh": "用奇数窗口抑制孤立噪点。"},
    search_aliases=["fmedian"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Median Filter source (Input Image).", "zh": "中值滤波的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Median Filter result (Output Image).", "zh": "中值滤波的输出图像。"},
        ),
    },
    parameters=(
        MEDIAN_KERNEL_SIZE_PARAMETER,
        FILTER_BLEND_WEIGHT_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_median_filter_node,
)
