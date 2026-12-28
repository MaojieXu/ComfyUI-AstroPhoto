"""Detect and repair hot and cold pixels automatically."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_cosmetic_correction_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    correction_blend_amount: Annotated[float, "amount"],
    is_cfa_image: Annotated[bool, "cfa"],
    is_hot_auto_check_enabled: Annotated[bool, "hot_auto_check"],
    hot_pixel_threshold: Annotated[float, "hot_auto_value"],
    is_cold_auto_check_enabled: Annotated[bool, "cold_auto_check"],
    cold_pixel_threshold: Annotated[float, "cold_auto_value"],
) -> None:
    """Bind CosmeticCorrection parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        correction_blend_amount: Amount.
        is_cfa_image: CFA image.
        is_hot_auto_check_enabled: Detect hot pixels.
        hot_pixel_threshold: Hot threshold.
        is_cold_auto_check_enabled: Detect cold pixels.
        cold_pixel_threshold: Cold threshold.
    """
    pixinsight_frame_adapter.run_view_process(
        "CosmeticCorrection",
        amount=correction_blend_amount,
        cfa=is_cfa_image,
        hotAutoCheck=is_hot_auto_check_enabled,
        hotAutoValue=hot_pixel_threshold,
        coldAutoCheck=is_cold_auto_check_enabled,
        coldAutoValue=cold_pixel_threshold,
        useAutoDetect=True,
    )


PIXINSIGHT_COSMETIC_CORRECTION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightCosmeticCorrection",
    title={"en": "PixInsight Cosmetic Correction", "zh": "PixInsight 瑕疵修复"},
    category={"en": "Image processing", "zh": "图像处理"},
    description={"en": "Detect and repair hot and cold pixels automatically.", "zh": "自动检测并修复热像素和冷像素。"},
    search_aliases=["CosmeticCorrection"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("amount", "Amount", "强度", 1.0, 0, 1, 0.01),
        create_process_control("cfa", "CFA image", "滤色阵列图像", False),
        create_process_control("hot_auto_check", "Detect hot pixels", "检测热像素", True),
        create_process_control("hot_auto_value", "Hot threshold", "热像素阈值", 3.0, 0, 50, 0.1),
        create_process_control("cold_auto_check", "Detect cold pixels", "检测冷像素", True),
        create_process_control("cold_auto_value", "Cold threshold", "冷像素阈值", 3.0, 0, 50, 0.1),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_cosmetic_correction_node,
)
