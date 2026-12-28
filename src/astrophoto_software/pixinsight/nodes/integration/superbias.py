"""Model column or row bias from a monochrome master bias."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_superbias_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    bias_pattern_direction: Annotated[str, "direction"],
    is_median_transform_enabled: Annotated[bool, "median_transform"],
    is_exclude_large_scale_enabled: Annotated[bool, "exclude_large_scale"],
    multiscale_layers_value: Annotated[int, "multiscale_layers"],
    trimming_factor_value: Annotated[float, "trimming_factor"],
) -> None:
    """Bind Superbias parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        bias_pattern_direction: Direction.
        is_median_transform_enabled: Median transform.
        is_exclude_large_scale_enabled: Exclude large scales.
        multiscale_layers_value: Layers.
        trimming_factor_value: Trimming.
    """
    pixinsight_frame_adapter.run_view_process(
        "Superbias",
        columns=bias_pattern_direction == "Columns",
        rows=bias_pattern_direction == "Rows",
        medianTransform=is_median_transform_enabled,
        excludeLargeScale=is_exclude_large_scale_enabled,
        multiscaleLayers=multiscale_layers_value,
        trimmingFactor=trimming_factor_value,
    )


PIXINSIGHT_SUPERBIAS_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightSuperbias",
    title={"en": "PixInsight Superbias", "zh": "PixInsight 超级偏置"},
    category={"en": "Integration", "zh": "叠加与归一化"},
    description={"en": "Model column or row bias from a monochrome master bias.", "zh": "从单色主偏置中提取列或行偏置结构。"},
    search_aliases=["Superbias"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("direction", "Direction", "方向", "Columns", choice_option_values=("Columns", "Rows")),
        create_process_control("median_transform", "Median transform", "中值变换", True),
        create_process_control("exclude_large_scale", "Exclude large scales", "排除大尺度", True),
        create_process_control("multiscale_layers", "Layers", "层数", 7, 1, 10, 1),
        create_process_control("trimming_factor", "Trimming", "截尾比例", 0.2, 0, 0.49, 0.01),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_superbias_node,
)
