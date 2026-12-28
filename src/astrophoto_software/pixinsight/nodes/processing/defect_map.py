"""Repair defects with a matching single-channel defect map."""

from typing import Annotated

from astrophoto.nodes import IMAGE_PATH_TYPE, BatchExecutionPolicy, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_defect_map_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    defect_replacement_method: Annotated[str, "operation"],
    neighborhood_structure_name: Annotated[str, "structure"],
    is_cfa_image: Annotated[bool, "is_cfa"],
) -> None:
    """Bind DefectMap parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        defect_replacement_method: Operation.
        neighborhood_structure_name: Structure.
        is_cfa_image: CFA image.
    """
    pixinsight_frame_adapter.run_view_process(
        "DefectMap",
        operation={"Mean": 0, "Gaussian": 1, "Minimum": 2, "Maximum": 3, "Median": 4}[defect_replacement_method],
        structure={"Square": 0, "Circular": 1, "Horizontal": 2, "Vertical": 3}[neighborhood_structure_name],
        isCFA=is_cfa_image,
    )


PIXINSIGHT_DEFECT_MAP_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightDefectMap",
    title={"en": "PixInsight Defect Map", "zh": "PixInsight 缺陷图修复"},
    category={"en": "Image processing", "zh": "图像处理"},
    description={"en": "Repair defects with a matching single-channel defect map.", "zh": "使用同尺寸单色缺陷图修复坏点。"},
    search_aliases=["DefectMap"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "reference": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Defect map path", "zh": "缺陷图路径"}),
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "operation", "Operation", "替换方法", "Median", choice_option_values=("Mean", "Gaussian", "Minimum", "Maximum", "Median")
        ),
        create_process_control(
            "structure", "Structure", "结构", "Square", choice_option_values=("Square", "Circular", "Horizontal", "Vertical")
        ),
        create_process_control("is_cfa", "CFA image", "滤色阵列图像", False),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_defect_map_node,
)
