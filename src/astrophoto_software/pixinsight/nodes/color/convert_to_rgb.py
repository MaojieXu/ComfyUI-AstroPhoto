"""Convert monochrome to three RGB channels."""

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT


def run_pixinsight_convert_to_rgb_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
) -> None:
    """Bind ConvertToRGBColor parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
    """
    pixinsight_frame_adapter.run_view_process(
        "ConvertToRGBColor",
    )


PIXINSIGHT_CONVERT_TO_RGB_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightConvertToRGBColor",
    title={"en": "PixInsight Convert To RGB Color", "zh": "PixInsight 转换为 RGB"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Convert monochrome to three RGB channels.", "zh": "将单色图转换为三通道 RGB 图像。"},
    search_aliases=["ConvertToRGBColor"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_convert_to_rgb_node,
)
