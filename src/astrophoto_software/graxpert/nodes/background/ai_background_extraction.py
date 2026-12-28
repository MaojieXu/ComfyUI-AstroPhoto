"""Estimate additive or multiplicative gradients with native AI extraction."""

from typing import Annotated

from astrophoto.nodes import IMAGE_PATH_TYPE, BatchExecutionPolicy, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import GraXpertFrameAdapter
from .controls import BACKGROUND_CORRECTION_CONTROL, BACKGROUND_OUTPUT_PORTS, BACKGROUND_SMOOTHING_CONTROL


def run_ai_background_extraction_node(
    frame_operation_adapter: GraXpertFrameAdapter,
    background_correction_method: Annotated[str, "correction"],
    background_smoothing_strength: Annotated[float, "smoothing"],
) -> None:
    """Configure native AI extraction.

    Args:
        frame_operation_adapter: Current frame.
        background_correction_method: Subtraction or division.
        background_smoothing_strength: Background smoothing factor.
    """
    frame_operation_adapter.run_frame_command(
        "background-extraction", interpolation="AI", correction=background_correction_method, smoothing=background_smoothing_strength
    )


AI_BACKGROUND_EXTRACTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoGraXpertAIBackgroundExtraction",
    title={"en": "GraXpert AI Background Extraction", "zh": "GraXpert AI 背景提取"},
    category={"en": "Background", "zh": "背景处理"},
    description={
        "en": "Use the installed AI model to remove gradients and return the background separately.",
        "zh": "使用已安装的 AI 模型校正背景梯度，同时输出背景模型。",
    },
    search_aliases=["BGE", "Gradient Removal", "去光害", "去梯度"],
    inputs={"image": FrameInputDefinition(IMAGE_PATH_TYPE, {"en": "Image path", "zh": "输入图像路径"})},
    outputs=BACKGROUND_OUTPUT_PORTS,
    parameters=(BACKGROUND_CORRECTION_CONTROL, BACKGROUND_SMOOTHING_CONTROL),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_ai_background_extraction_node,
)
