"""Erode, dilate or select structures with the native square element."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_morphological_transformation_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    morphology_operator_name: Annotated[str, "operator"],
    interlacing_distance_value: Annotated[int, "interlacing_distance"],
    low_threshold_value: Annotated[float, "low_threshold"],
    high_threshold_value: Annotated[float, "high_threshold"],
    number_of_iterations_value: Annotated[int, "number_of_iterations"],
    morphology_blend_amount: Annotated[float, "amount"],
    selection_point_value: Annotated[float, "selection_point"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind MorphologicalTransformation parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        morphology_operator_name: Operator.
        interlacing_distance_value: Interlacing.
        low_threshold_value: Low threshold.
        high_threshold_value: High threshold.
        number_of_iterations_value: Iterations.
        morphology_blend_amount: Amount.
        selection_point_value: Selection point.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "MorphologicalTransformation",
        is_mask_inverted=is_mask_inverted,
        operator={"Erosion": 0, "Dilation": 1, "Opening": 2, "Closing": 3, "Median": 4, "Selection": 5, "Midpoint": 6}[
            morphology_operator_name
        ],
        interlacingDistance=interlacing_distance_value,
        lowThreshold=low_threshold_value,
        highThreshold=high_threshold_value,
        numberOfIterations=number_of_iterations_value,
        amount=morphology_blend_amount,
        selectionPoint=selection_point_value,
    )


PIXINSIGHT_MORPHOLOGICAL_TRANSFORMATION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightMorphologicalTransformation",
    title={"en": "PixInsight Morphological Transformation", "zh": "PixInsight 形态学变换"},
    category={"en": "Detail", "zh": "细节"},
    description={
        "en": "Erode, dilate or select structures with the native square element.",
        "zh": "使用原生方形结构元素腐蚀、膨胀或筛选结构。",
    },
    search_aliases=["MorphologicalTransformation"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "operator",
            "Operator",
            "操作",
            "Erosion",
            choice_option_values=("Erosion", "Dilation", "Opening", "Closing", "Median", "Selection", "Midpoint"),
        ),
        create_process_control("interlacing_distance", "Interlacing", "交错距离", 1, 1, 16, 1),
        create_process_control("low_threshold", "Low threshold", "低阈值", 0.0, 0, 1, 0.001),
        create_process_control("high_threshold", "High threshold", "高阈值", 0.0, 0, 1, 0.001),
        create_process_control("number_of_iterations", "Iterations", "迭代次数", 1, 1, 10, 1),
        create_process_control("amount", "Amount", "强度", 1.0, 0, 1, 0.01),
        create_process_control("selection_point", "Selection point", "选择点", 0.5, 0, 1, 0.01, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_morphological_transformation_node,
)
