"""Reveal local detail with contrast-limited histogram equalization."""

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

CONTRAST_CLIP_LIMIT_PARAMETER = NodeParameterFactory.create_float_parameter(
    id="limit",
    title={"en": "Clip limit", "zh": "对比度上限"},
    description={"en": "High limits can amplify noise in dark regions.", "zh": "过高会放大噪点。"},
    default=2.0,
    min=0.01,
    max=100,
    step=0.01,
)

HISTOGRAM_TILE_COUNT_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="tiles",
    title={"en": "Grid size", "zh": "网格大小"},
    description={"en": "Set the grid density for local histogram equalization.", "zh": "选择直方图均衡的网格大小。"},
    default=8,
    min=2,
    max=64,
    step=1,
)


def run_siril_adaptive_contrast_node(
    siril_frame_adapter: SirilFrameAdapter,
    contrast_clip_limit: Annotated[float, "limit"],
    histogram_tile_count: Annotated[int, "tiles"],
) -> None:
    """Build the Siril commands for adaptive local contrast.

    Args:
        siril_frame_adapter: Commands for the current operation.
        contrast_clip_limit: Clip limit.
        histogram_tile_count: Grid size.
    """
    siril_frame_adapter.run_frame_command("clahe", contrast_clip_limit, histogram_tile_count)


SIRIL_ADAPTIVE_CONTRAST_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilAdaptiveContrast",
    title={"en": "Siril Adaptive Local Contrast", "zh": "Siril 自适应局部对比度"},
    category={"en": "Detail", "zh": "降噪与细节"},
    description={
        "en": "Reveal local detail with contrast-limited histogram equalization.",
        "zh": "利用限幅直方图均衡增强局部反差。",
    },
    search_aliases=["clahe"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Adaptive Local Contrast source (Input Image).", "zh": "自适应局部对比度的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Adaptive Local Contrast result (Output Image).", "zh": "自适应局部对比度的输出图像。"},
        ),
    },
    parameters=(
        CONTRAST_CLIP_LIMIT_PARAMETER,
        HISTOGRAM_TILE_COUNT_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_adaptive_contrast_node,
)
