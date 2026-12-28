"""Merge registered mosaic panels on a common canvas."""

from typing import Annotated

from astrophoto.nodes import SEQUENCE_PATH_TYPE, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_gradient_merge_mosaic_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    mosaic_blending_method: Annotated[str, "type"],
    boundary_shrink_count: Annotated[int, "n_shrink_count"],
    feather_radius_pixels: Annotated[int, "n_feather_radius"],
    black_point_value: Annotated[float, "black_point"],
) -> None:
    """Bind GradientMergeMosaic parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        mosaic_blending_method: Combination.
        boundary_shrink_count: Shrink count.
        feather_radius_pixels: Feather radius.
        black_point_value: Black point.
    """
    pixinsight_frame_adapter.run_global_process(
        "GradientMergeMosaic",
        type={"Overlay": 0, "Average": 1}[mosaic_blending_method],
        nShrinkCount=boundary_shrink_count,
        nFeatherRadius=feather_radius_pixels,
        blackPoint=black_point_value,
        generateMask=False,
    )


PIXINSIGHT_GRADIENT_MERGE_MOSAIC_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightGradientMergeMosaic",
    title={"en": "PixInsight Gradient Merge Mosaic", "zh": "PixInsight 渐变融合拼接"},
    category={"en": "Integration", "zh": "叠加与归一化"},
    description={"en": "Merge registered mosaic panels on a common canvas.", "zh": "将已投影到同一尺寸画布的拼接分区按渐变融合。"},
    search_aliases=["GradientMergeMosaic"],
    inputs={"sequence": FrameInputDefinition(SEQUENCE_PATH_TYPE, {"en": "Sequence path", "zh": "序列路径"})},
    trial_policy="disabled",
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("type", "Combination", "合成方式", "Average", choice_option_values=("Overlay", "Average")),
        create_process_control("n_shrink_count", "Shrink count", "收缩次数", 1, 0, 10, 1),
        create_process_control("n_feather_radius", "Feather radius", "羽化半径", 10, 0, 250, 1),
        create_process_control("black_point", "Black point", "黑场", 0.0, 0, 1, 0.001),
    ),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_gradient_merge_mosaic_node,
)
