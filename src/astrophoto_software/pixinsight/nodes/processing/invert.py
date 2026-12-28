"""Invert image intensities."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT


def run_pixinsight_invert_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind Invert parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "Invert",
        is_mask_inverted=is_mask_inverted,
    )


PIXINSIGHT_INVERT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightInvert",
    title={"en": "PixInsight Invert", "zh": "PixInsight 反相"},
    category={"en": "Image processing", "zh": "图像处理"},
    description={"en": "Invert image intensities.", "zh": "反转图像明暗，适合反相蒙版。"},
    search_aliases=["Invert"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(INVERT_MASK_PARAMETER,),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_invert_node,
)
