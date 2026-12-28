"""Reveal faint structures while retaining color."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_arcsinh_stretch_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    arcsinh_stretch_factor: Annotated[float, "stretch"],
    black_point_value: Annotated[float, "black_point"],
    is_protect_highlights_enabled: Annotated[bool, "protect_highlights"],
    is_use_rgbws_enabled: Annotated[bool, "use_rgbws"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind ArcsinhStretch parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        arcsinh_stretch_factor: Stretch factor.
        black_point_value: Black point.
        is_protect_highlights_enabled: Protect highlights.
        is_use_rgbws_enabled: Use RGB working space.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "ArcsinhStretch",
        is_mask_inverted=is_mask_inverted,
        stretch=arcsinh_stretch_factor,
        blackPoint=black_point_value,
        protectHighlights=is_protect_highlights_enabled,
        useRGBWS=is_use_rgbws_enabled,
    )


PIXINSIGHT_ARCSINH_STRETCH_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightArcsinhStretch",
    title={"en": "PixInsight Arcsinh Stretch", "zh": "PixInsight 反双曲正弦拉伸"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Reveal faint structures while retaining color.", "zh": "拉伸暗弱结构，同时保留色彩。"},
    search_aliases=["ArcsinhStretch"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("stretch", "Stretch factor", "拉伸倍数", 1.0, 1, 1000, 0.1),
        create_process_control("black_point", "Black point", "黑场", 0.0, 0, 0.99, 0.0001),
        create_process_control("protect_highlights", "Protect highlights", "保护高光", False),
        create_process_control("use_rgbws", "Use RGB working space", "使用 RGB 工作空间", False),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_arcsinh_stretch_node,
)
