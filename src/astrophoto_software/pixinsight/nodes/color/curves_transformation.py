"""Adjust three interior control points on the combined intensity curve."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_curves_transformation_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    curve_shadow_level: Annotated[float, "shadows"],
    curve_midtone_level: Annotated[float, "midtones"],
    curve_highlight_level: Annotated[float, "highlights"],
    curve_interpolation_method: Annotated[str, "interpolation"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind CurvesTransformation parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        curve_shadow_level: Output at 0.25.
        curve_midtone_level: Output at 0.50.
        curve_highlight_level: Output at 0.75.
        curve_interpolation_method: Interpolation.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "CurvesTransformation",
        is_mask_inverted=is_mask_inverted,
        K=[[0, 0], [0.25, curve_shadow_level], [0.5, curve_midtone_level], [0.75, curve_highlight_level], [1, 1]],
        Kt={"AkimaSubsplines": 2, "CubicSpline": 0, "Linear": 1}[curve_interpolation_method],
    )


PIXINSIGHT_CURVES_TRANSFORMATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightCurvesTransformation",
    title={"en": "PixInsight Curves Transformation", "zh": "PixInsight 曲线变换"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Adjust three interior control points on the combined intensity curve.", "zh": "调整总亮度曲线的三个内部控制点。"},
    search_aliases=["CurvesTransformation"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("shadows", "Output at 0.25", "暗部输出（输入 0.25）", 0.25, 0, 1, 0.001),
        create_process_control("midtones", "Output at 0.50", "中间调输出（输入 0.50）", 0.5, 0, 1, 0.001),
        create_process_control("highlights", "Output at 0.75", "亮部输出（输入 0.75）", 0.75, 0, 1, 0.001),
        create_process_control(
            "interpolation", "Interpolation", "插值", "AkimaSubsplines", choice_option_values=("AkimaSubsplines", "CubicSpline", "Linear")
        ),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_curves_transformation_node,
)
