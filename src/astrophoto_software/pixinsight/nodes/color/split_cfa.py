"""Split a monochrome raw frame into four half-size planes."""

from astrophoto.nodes import IMAGE_PATH_TYPE, BatchExecutionPolicy, FrameOutputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT


def run_pixinsight_split_cfa_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
) -> None:
    """Bind SplitCFA parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
    """
    pixinsight_frame_adapter.run_view_process(
        "SplitCFA",
    )


PIXINSIGHT_SPLIT_CFA_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightSplitCFA",
    title={"en": "PixInsight Split CFA", "zh": "PixInsight 拆分 CFA"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Split a monochrome raw frame into four half-size planes.", "zh": "将宽高为偶数的单色原始图拆为四张半尺寸分量图。"},
    search_aliases=["SplitCFA"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={
        "cfa0": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "CFA 0 path", "zh": "CFA 0 分量路径"}),
        "cfa1": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "CFA 1 path", "zh": "CFA 1 分量路径"}),
        "cfa2": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "CFA 2 path", "zh": "CFA 2 分量路径"}),
        "cfa3": FrameOutputDefinition(IMAGE_PATH_TYPE, {"en": "CFA 3 path", "zh": "CFA 3 分量路径"}),
    },
    parameters=(),
    trial_policy="disabled",
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_split_cfa_node,
)
