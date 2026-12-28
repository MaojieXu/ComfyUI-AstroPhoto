"""Convert RGB to monochrome."""

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT


def run_pixinsight_convert_to_grayscale_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
) -> None:
    """Bind ConvertToGrayscale parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
    """
    pixinsight_frame_adapter.run_view_process(
        "ConvertToGrayscale",
    )


PIXINSIGHT_CONVERT_TO_GRAYSCALE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightConvertToGrayscale",
    title={"en": "PixInsight Convert To Grayscale", "zh": "PixInsight 转换为灰度"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Convert RGB to monochrome.", "zh": "将 RGB 图像转换为单色图像。"},
    search_aliases=["ConvertToGrayscale"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_convert_to_grayscale_node,
)
