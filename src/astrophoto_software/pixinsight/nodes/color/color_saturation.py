"""Set saturation at six hue positions."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_color_saturation_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    hue_shift_value: Annotated[float, "hue_shift"],
    red_saturation_gain: Annotated[float, "red"],
    yellow_saturation_gain: Annotated[float, "yellow"],
    green_saturation_gain: Annotated[float, "green"],
    cyan_saturation_gain: Annotated[float, "cyan"],
    blue_saturation_gain: Annotated[float, "blue"],
    magenta_saturation_gain: Annotated[float, "magenta"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind ColorSaturation parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        hue_shift_value: Hue shift.
        red_saturation_gain: red.
        yellow_saturation_gain: yellow.
        green_saturation_gain: green.
        cyan_saturation_gain: cyan.
        blue_saturation_gain: blue.
        magenta_saturation_gain: magenta.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "ColorSaturation",
        is_mask_inverted=is_mask_inverted,
        hueShift=hue_shift_value,
        HS=[
            [0, red_saturation_gain],
            [1 / 6, yellow_saturation_gain],
            [2 / 6, green_saturation_gain],
            [0.5, cyan_saturation_gain],
            [4 / 6, blue_saturation_gain],
            [5 / 6, magenta_saturation_gain],
            [1, red_saturation_gain],
        ],
    )


PIXINSIGHT_COLOR_SATURATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightColorSaturation",
    title={"en": "PixInsight Color Saturation", "zh": "PixInsight 色彩饱和度"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Set saturation at six hue positions.", "zh": "按六个色相控制点调整饱和度。"},
    search_aliases=["ColorSaturation"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("hue_shift", "Hue shift", "色相偏移", 0.0, 0, 1, 0.001),
        create_process_control("red", "red", "红色", 0.0, -1, 1, 0.01),
        create_process_control("yellow", "yellow", "黄色", 0.0, -1, 1, 0.01),
        create_process_control("green", "green", "绿色", 0.0, -1, 1, 0.01),
        create_process_control("cyan", "cyan", "青色", 0.0, -1, 1, 0.01),
        create_process_control("blue", "blue", "蓝色", 0.0, -1, 1, 0.01),
        create_process_control("magenta", "magenta", "紫色", 0.0, -1, 1, 0.01, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_color_saturation_node,
)
