"""Create a monochrome mask from a brightness interval."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_range_selection_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    low_range_value: Annotated[float, "low_range"],
    high_range_value: Annotated[float, "high_range"],
    range_fuzziness_value: Annotated[float, "fuzziness"],
    range_smoothness_value: Annotated[float, "smoothness"],
    is_screening_enabled: Annotated[bool, "screening"],
    is_invert_enabled: Annotated[bool, "invert"],
) -> None:
    """Bind RangeSelection parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        low_range_value: Lower limit.
        high_range_value: Upper limit.
        range_fuzziness_value: Fuzziness.
        range_smoothness_value: Smoothness.
        is_screening_enabled: Screening.
        is_invert_enabled: Invert.

    Raises:
        ValueError: An interval is reversed or empty.
    """
    if low_range_value >= high_range_value:
        raise ValueError("Invalid RangeSelection range: check lowRange, highRange")
    pixinsight_frame_adapter.run_view_process(
        "RangeSelection",
        lowRange=low_range_value,
        highRange=high_range_value,
        fuzziness=range_fuzziness_value,
        smoothness=range_smoothness_value,
        screening=is_screening_enabled,
        invert=is_invert_enabled,
        toLightness=True,
    )


PIXINSIGHT_RANGE_SELECTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightRangeSelection",
    title={"en": "PixInsight Range Selection", "zh": "PixInsight 范围选择"},
    category={"en": "Masks", "zh": "蒙版"},
    description={"en": "Create a monochrome mask from a brightness interval.", "zh": "按亮度范围生成单色蒙版。"},
    search_aliases=["RangeSelection"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("low_range", "Lower limit", "下限", 0.0, 0, 1, 0.001),
        create_process_control("high_range", "Upper limit", "上限", 1.0, 0, 1, 0.001),
        create_process_control("fuzziness", "Fuzziness", "过渡宽度", 0.0, 0, 1, 0.01),
        create_process_control("smoothness", "Smoothness", "平滑度", 0.0, 0, 100, 0.1),
        create_process_control("screening", "Screening", "滤色", False),
        create_process_control("invert", "Invert", "反相", False),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_range_selection_node,
)
