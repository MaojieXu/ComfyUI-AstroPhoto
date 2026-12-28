"""Reassemble four equal monochrome CFA planes."""

from astrophoto.nodes import IMAGE_PATH_TYPE, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_OUTPUT_PORT


def run_pixinsight_merge_cfa_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
) -> None:
    """Bind MergeCFA parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
    """
    pixinsight_frame_adapter.run_global_process(
        "MergeCFA",
    )


PIXINSIGHT_MERGE_CFA_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightMergeCFA",
    title={"en": "PixInsight Merge CFA", "zh": "PixInsight 合并 CFA"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Reassemble four equal monochrome CFA planes.", "zh": "按 CFA 编号合并四张同尺寸单色分量图。"},
    search_aliases=["MergeCFA"],
    inputs={
        "cfa0": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "CFA 0 path", "zh": "CFA 0 分量路径"}),
        "cfa1": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "CFA 1 path", "zh": "CFA 1 分量路径"}),
        "cfa2": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "CFA 2 path", "zh": "CFA 2 分量路径"}),
        "cfa3": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "CFA 3 path", "zh": "CFA 3 分量路径"}),
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_merge_cfa_node,
)
