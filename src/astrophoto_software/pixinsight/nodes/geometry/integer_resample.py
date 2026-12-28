"""Reduce dimensions by an integer factor."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_integer_resample_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    dimension_reduction_factor: Annotated[int, "factor"],
    downsampling_mode_value: Annotated[str, "downsampling_mode"],
    is_gamma_correction_enabled: Annotated[bool, "gamma_correction"],
) -> None:
    """Bind IntegerResample parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        dimension_reduction_factor: Reduction factor.
        downsampling_mode_value: Reduction.
        is_gamma_correction_enabled: Gamma correction.
    """
    pixinsight_frame_adapter.run_view_process(
        "IntegerResample",
        zoomFactor=-dimension_reduction_factor,
        downsamplingMode={"Average": 0, "Median": 1, "Maximum": 2, "Minimum": 3}[downsampling_mode_value],
        gammaCorrection=is_gamma_correction_enabled,
        noGUIMessages=True,
    )


PIXINSIGHT_INTEGER_RESAMPLE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightIntegerResample",
    title={"en": "PixInsight Integer Resample", "zh": "PixInsight 整数倍缩小"},
    category={"en": "Geometry", "zh": "几何处理"},
    description={"en": "Reduce dimensions by an integer factor.", "zh": "按整数倍率缩小图像。"},
    search_aliases=["IntegerResample"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("factor", "Reduction factor", "缩小倍数", 2, 2, 16, 1),
        create_process_control(
            "downsampling_mode", "Reduction", "降采样方式", "Average", choice_option_values=("Average", "Median", "Maximum", "Minimum")
        ),
        create_process_control("gamma_correction", "Gamma correction", "伽马校正", False),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_integer_resample_node,
)
