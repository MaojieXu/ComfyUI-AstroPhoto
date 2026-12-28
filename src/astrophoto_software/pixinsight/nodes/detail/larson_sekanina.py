"""Emphasize comet features around a pixel center."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_larson_sekanina_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    center_x_value: Annotated[float, "center_x"],
    center_y_value: Annotated[float, "center_y"],
    radius_increment_value: Annotated[float, "radius_increment"],
    angle_increment_value: Annotated[float, "angle_increment"],
    filter_blend_amount: Annotated[float, "amount"],
    filter_threshold_value: Annotated[float, "threshold"],
    filter_deringing_amount: Annotated[float, "deringing"],
    is_use_luminance_enabled: Annotated[bool, "use_luminance"],
    is_high_pass_enabled: Annotated[bool, "high_pass"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind LarsonSekanina parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        center_x_value: Center X.
        center_y_value: Center Y.
        radius_increment_value: Radial increment.
        angle_increment_value: Angular increment.
        filter_blend_amount: Amount.
        filter_threshold_value: Threshold.
        filter_deringing_amount: Deringing.
        is_use_luminance_enabled: Luminance.
        is_high_pass_enabled: High pass.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "LarsonSekanina",
        is_mask_inverted=is_mask_inverted,
        centerX=center_x_value,
        centerY=center_y_value,
        radiusIncrement=radius_increment_value,
        angleIncrement=angle_increment_value,
        amount=filter_blend_amount,
        threshold=filter_threshold_value,
        deringing=filter_deringing_amount,
        useLuminance=is_use_luminance_enabled,
        highPass=is_high_pass_enabled,
    )


PIXINSIGHT_LARSON_SEKANINA_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightLarsonSekanina",
    title={"en": "PixInsight Larson Sekanina", "zh": "PixInsight 彗星径向增强"},
    category={"en": "Detail", "zh": "细节"},
    description={"en": "Emphasize comet features around a pixel center.", "zh": "围绕指定像素中心增强彗星喷流等径向结构。"},
    search_aliases=["LarsonSekanina"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("center_x", "Center X", "中心横坐标", 0.0, 0, 100000, 0.1),
        create_process_control("center_y", "Center Y", "中心纵坐标", 0.0, 0, 100000, 0.1),
        create_process_control("radius_increment", "Radial increment", "径向增量", 1.0, 0, 100, 0.1),
        create_process_control("angle_increment", "Angular increment", "角度增量", 1.0, 0, 90, 0.1),
        create_process_control("amount", "Amount", "强度", 0.1, 0, 1, 0.01),
        create_process_control("threshold", "Threshold", "阈值", 0.0, 0, 1, 0.001),
        create_process_control("deringing", "Deringing", "去振铃", 0.0, 0, 1, 0.01, is_advanced_control=True),
        create_process_control("use_luminance", "Luminance", "处理亮度", True, is_advanced_control=True),
        create_process_control("high_pass", "High pass", "高通", False, is_advanced_control=True),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_larson_sekanina_node,
)
