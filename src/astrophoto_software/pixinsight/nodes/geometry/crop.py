"""Remove a specified number of pixels from each edge."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_crop_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    left_margin_value: Annotated[int, "left_margin"],
    top_margin_value: Annotated[int, "top_margin"],
    right_margin_value: Annotated[int, "right_margin"],
    bottom_margin_value: Annotated[int, "bottom_margin"],
) -> None:
    """Bind Crop parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        left_margin_value: left (px).
        top_margin_value: top (px).
        right_margin_value: right (px).
        bottom_margin_value: bottom (px).
    """
    pixinsight_frame_adapter.run_view_process(
        "Crop",
        leftMargin=-left_margin_value,
        topMargin=-top_margin_value,
        rightMargin=-right_margin_value,
        bottomMargin=-bottom_margin_value,
        noGUIMessages=True,
    )


PIXINSIGHT_CROP_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightCrop",
    title={"en": "PixInsight Crop", "zh": "PixInsight 按边裁剪"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Remove a specified number of pixels from each edge.", "zh": "按像素从四条边向内裁剪。"},
    search_aliases=["Crop"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("left_margin", "left (px)", "左边（像素）", 0, 0, 100000, 1),
        create_process_control("top_margin", "top (px)", "上边（像素）", 0, 0, 100000, 1),
        create_process_control("right_margin", "right (px)", "右边（像素）", 0, 0, 100000, 1),
        create_process_control("bottom_margin", "bottom (px)", "下边（像素）", 0, 0, 100000, 1),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_crop_node,
)
