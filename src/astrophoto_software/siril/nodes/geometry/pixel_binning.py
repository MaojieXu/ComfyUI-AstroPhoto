"""Combine neighboring sensor pixels by mean or sum."""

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

BINNING_BLOCK_SIZE_PARAMETER = NodeParameterFactory.create_integer_parameter(
    id="coefficient",
    title={"en": "Binning factor", "zh": "合并倍数"},
    description={"en": "Use 2 to combine each block of four pixels.", "zh": "2 表示合并每组 2×2 像素。"},
    default=2,
    min=2,
    max=16,
    step=1,
)

USE_PIXEL_SUM_PARAMETER = NodeParameterFactory.create_boolean_parameter(
    id="sum",
    title={"en": "Sum", "zh": "使用求和"},
    description={"en": "Sum each block instead of averaging it.", "zh": "关闭时取平均值。"},
    default=False,
)


def run_siril_pixel_binning_node(
    siril_frame_adapter: SirilFrameAdapter,
    binning_block_size: Annotated[int, "coefficient"],
    use_pixel_sum: Annotated[bool, "sum"],
) -> None:
    """Build the Siril commands for pixel binning.

    Args:
        siril_frame_adapter: Commands for the current operation.
        binning_block_size: Binning factor.
        use_pixel_sum: Sum.
    """
    siril_frame_adapter.run_frame_command("binxy", binning_block_size, "-sum" if use_pixel_sum else None)


SIRIL_PIXEL_BINNING_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoSirilPixelBinning",
    title={"en": "Siril Pixel Binning", "zh": "Siril 像素合并"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Combine neighboring sensor pixels by mean or sum.", "zh": "将相邻像素合并为平均值或总和。"},
    search_aliases=["binxy"],
    inputs={
        "image": FrameInputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Input Image Path", "zh": "输入图像路径"},
            port_description_text={"en": "Pixel Binning source (Input Image).", "zh": "像素合并的输入图像。"},
        ),
    },
    outputs={
        "image": FrameOutputDefinition(
            port_media_type=IMAGE_PATH_TYPE,
            port_title_text={"en": "Output Image Path", "zh": "输出图像路径"},
            port_description_text={"en": "Pixel Binning result (Output Image).", "zh": "像素合并的输出图像。"},
        ),
    },
    parameters=(
        BINNING_BLOCK_SIZE_PARAMETER,
        USE_PIXEL_SUM_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    trial_policy="disabled",
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_siril_pixel_binning_node,
)
