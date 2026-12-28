"""Combine three monochrome components in the selected color space."""

from typing import Annotated

from astrophoto.nodes import IMAGE_PATH_TYPE, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_channel_combination_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    color_space_value: Annotated[str, "color_space"],
) -> None:
    """Bind ChannelCombination parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        color_space_value: Color space.
    """
    pixinsight_frame_adapter.run_global_process(
        "ChannelCombination",
        colorSpace={"RGB": 0, "CIEXYZ": 1, "CIELab": 2, "CIELch": 3, "HSV": 4, "HSI": 5}[color_space_value],
        inheritAstrometricSolution=False,
    )


PIXINSIGHT_CHANNEL_COMBINATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightChannelCombination",
    title={"en": "PixInsight Channel Combination", "zh": "PixInsight 通道合成"},
    category={"en": "Color", "zh": "色彩"},
    description={
        "en": "Combine three monochrome components in the selected color space.",
        "zh": "按颜色空间顺序连接三幅等尺寸单色图，如 R、G、B 或 L、a、b。",
    },
    search_aliases=["ChannelCombination"],
    inputs={
        "first": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Component 1 path", "zh": "分量 1 路径"}),
        "second": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Component 2 path", "zh": "分量 2 路径"}),
        "third": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Component 3 path", "zh": "分量 3 路径"}),
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "color_space", "Color space", "颜色空间", "RGB", choice_option_values=("RGB", "CIEXYZ", "CIELab", "CIELch", "HSV", "HSI")
        ),
    ),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_channel_combination_node,
)
