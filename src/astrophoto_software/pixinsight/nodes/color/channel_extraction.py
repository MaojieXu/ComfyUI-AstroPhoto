"""Extract three monochrome components in the selected color space."""

from typing import Annotated

from astrophoto.nodes import IMAGE_PATH_TYPE, BatchExecutionPolicy, FrameOutputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, create_process_control


def run_pixinsight_channel_extraction_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    color_space_value: Annotated[str, "color_space"],
) -> None:
    """Bind ChannelExtraction parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        color_space_value: Color space.
    """
    pixinsight_frame_adapter.run_view_process(
        "ChannelExtraction",
        colorSpace={"RGB": 0, "CIEXYZ": 1, "CIELab": 2, "CIELch": 3, "HSV": 4, "HSI": 5}[color_space_value],
        inheritAstrometricSolution=False,
    )


PIXINSIGHT_CHANNEL_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightChannelExtraction",
    title={"en": "PixInsight Channel Extraction", "zh": "PixInsight 通道提取"},
    category={"en": "Color", "zh": "色彩"},
    description={
        "en": "Extract three monochrome components in the selected color space.",
        "zh": "按所选颜色空间的分量顺序分别输出三张单色图。",
    },
    search_aliases=["ChannelExtraction"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={
        "first": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Component 1 path", "zh": "分量 1路径"}),
        "second": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Component 2 path", "zh": "分量 2路径"}),
        "third": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "Component 3 path", "zh": "分量 3路径"}),
    },
    parameters=(
        create_process_control(
            "color_space", "Color space", "颜色空间", "RGB", choice_option_values=("RGB", "CIEXYZ", "CIELab", "CIELch", "HSV", "HSI")
        ),
    ),
    trial_policy="disabled",
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_channel_extraction_node,
)
