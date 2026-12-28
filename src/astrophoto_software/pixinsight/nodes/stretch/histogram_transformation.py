"""Set shadows, midtones and highlights per channel."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_histogram_transformation_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    combined_shadows_value: Annotated[float, "combined_shadows"],
    combined_midtones_value: Annotated[float, "combined_midtones"],
    combined_highlights_value: Annotated[float, "combined_highlights"],
    combined_low_range_value: Annotated[float, "combined_low_range"],
    combined_high_range_value: Annotated[float, "combined_high_range"],
    red_shadows_value: Annotated[float, "red_shadows"],
    red_midtones_value: Annotated[float, "red_midtones"],
    red_highlights_value: Annotated[float, "red_highlights"],
    red_low_range_value: Annotated[float, "red_low_range"],
    red_high_range_value: Annotated[float, "red_high_range"],
    green_shadows_value: Annotated[float, "green_shadows"],
    green_midtones_value: Annotated[float, "green_midtones"],
    green_highlights_value: Annotated[float, "green_highlights"],
    green_low_range_value: Annotated[float, "green_low_range"],
    green_high_range_value: Annotated[float, "green_high_range"],
    blue_shadows_value: Annotated[float, "blue_shadows"],
    blue_midtones_value: Annotated[float, "blue_midtones"],
    blue_highlights_value: Annotated[float, "blue_highlights"],
    blue_low_range_value: Annotated[float, "blue_low_range"],
    blue_high_range_value: Annotated[float, "blue_high_range"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind HistogramTransformation parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        combined_shadows_value: combined shadows.
        combined_midtones_value: combined midtones.
        combined_highlights_value: combined highlights.
        combined_low_range_value: combined lowRange.
        combined_high_range_value: combined highRange.
        red_shadows_value: red shadows.
        red_midtones_value: red midtones.
        red_highlights_value: red highlights.
        red_low_range_value: red lowRange.
        red_high_range_value: red highRange.
        green_shadows_value: green shadows.
        green_midtones_value: green midtones.
        green_highlights_value: green highlights.
        green_low_range_value: green lowRange.
        green_high_range_value: green highRange.
        blue_shadows_value: blue shadows.
        blue_midtones_value: blue midtones.
        blue_highlights_value: blue highlights.
        blue_low_range_value: blue lowRange.
        blue_high_range_value: blue highRange.
        is_mask_inverted: Reverse the optional protection mask.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if (
        combined_shadows_value >= combined_highlights_value
        or red_shadows_value >= red_highlights_value
        or green_shadows_value >= green_highlights_value
        or blue_shadows_value >= blue_highlights_value
    ):
        raise ValueError(
            "Invalid HistogramTransformation range: check combinedShadows, combinedHighlights, redShadows, redHighlights, greenShadows, greenHighlights, blueShadows, blueHighlights"
        )
    pixinsight_frame_adapter.run_view_process(
        "HistogramTransformation",
        is_mask_inverted=is_mask_inverted,
        H=[
            [red_shadows_value, red_midtones_value, red_highlights_value, red_low_range_value, red_high_range_value],
            [green_shadows_value, green_midtones_value, green_highlights_value, green_low_range_value, green_high_range_value],
            [blue_shadows_value, blue_midtones_value, blue_highlights_value, blue_low_range_value, blue_high_range_value],
            [
                combined_shadows_value,
                combined_midtones_value,
                combined_highlights_value,
                combined_low_range_value,
                combined_high_range_value,
            ],
            [0, 0.5, 1, 0, 1],
        ],
    )


PIXINSIGHT_HISTOGRAM_TRANSFORMATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightHistogramTransformation",
    title={"en": "PixInsight Histogram Transformation", "zh": "PixInsight 直方图变换"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Set shadows, midtones and highlights per channel.", "zh": "按通道设置黑场、中间调与白场，正式改变像素值。"},
    search_aliases=["HistogramTransformation", "HT"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("combined_shadows", "combined shadows", "总通道黑场", 0.0, 0, 1, 0.0001),
        create_process_control("combined_midtones", "combined midtones", "总通道中间调", 0.5, 0, 1, 0.0001),
        create_process_control("combined_highlights", "combined highlights", "总通道白场", 1.0, 0, 1, 0.0001),
        create_process_control("combined_low_range", "combined lowRange", "总通道输出下界", 0.0, -10, 0, 0.0001),
        create_process_control("combined_high_range", "combined highRange", "总通道输出上界", 1.0, 1, 10, 0.0001),
        create_process_control("red_shadows", "red shadows", "红通道黑场", 0.0, 0, 1, 0.0001),
        create_process_control("red_midtones", "red midtones", "红通道中间调", 0.5, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("red_highlights", "red highlights", "红通道白场", 1.0, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("red_low_range", "red lowRange", "红通道输出下界", 0.0, -10, 0, 0.0001, is_advanced_control=True),
        create_process_control("red_high_range", "red highRange", "红通道输出上界", 1.0, 1, 10, 0.0001, is_advanced_control=True),
        create_process_control("green_shadows", "green shadows", "绿通道黑场", 0.0, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("green_midtones", "green midtones", "绿通道中间调", 0.5, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("green_highlights", "green highlights", "绿通道白场", 1.0, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("green_low_range", "green lowRange", "绿通道输出下界", 0.0, -10, 0, 0.0001, is_advanced_control=True),
        create_process_control("green_high_range", "green highRange", "绿通道输出上界", 1.0, 1, 10, 0.0001, is_advanced_control=True),
        create_process_control("blue_shadows", "blue shadows", "蓝通道黑场", 0.0, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("blue_midtones", "blue midtones", "蓝通道中间调", 0.5, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("blue_highlights", "blue highlights", "蓝通道白场", 1.0, 0, 1, 0.0001, is_advanced_control=True),
        create_process_control("blue_low_range", "blue lowRange", "蓝通道输出下界", 0.0, -10, 0, 0.0001, is_advanced_control=True),
        create_process_control("blue_high_range", "blue highRange", "蓝通道输出上界", 1.0, 1, 10, 0.0001, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_histogram_transformation_node,
)
