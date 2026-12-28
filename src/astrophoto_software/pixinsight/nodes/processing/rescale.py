"""Rescale pixel values to the unit interval."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_rescale_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    rescaling_mode_name: Annotated[str, "mode"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind Rescale parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        rescaling_mode_name: Mode.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "Rescale",
        is_mask_inverted=is_mask_inverted,
        mode={"RGBK": 0, "RGBK_Individual": 1, "CIEL": 2, "CIEY": 3}[rescaling_mode_name],
    )


PIXINSIGHT_RESCALE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightRescale",
    title={"en": "PixInsight Rescale", "zh": "PixInsight 重映射亮度"},
    category={"en": "Image processing", "zh": "图像处理"},
    description={"en": "Rescale pixel values to the unit interval.", "zh": "将像素值重映射到 0 至 1 范围。"},
    search_aliases=["Rescale"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("mode", "Mode", "处理通道", "RGBK", choice_option_values=("RGBK", "RGBK_Individual", "CIEL", "CIEY")),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_rescale_node,
)
