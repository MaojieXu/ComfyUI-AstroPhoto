"""Combine aligned exposures in the gradient domain."""

from typing import Annotated

from astrophoto.nodes import SEQUENCE_PATH_TYPE, FrameInputDefinition, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_gradient_hdr_composition_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    logarithmic_bias_value: Annotated[float, "d_log_bias"],
    is_b_keep_log_enabled: Annotated[bool, "b_keep_log"],
    is_b_negative_bias_enabled: Annotated[bool, "b_negative_bias"],
) -> None:
    """Bind GradientHDRComposition parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        logarithmic_bias_value: Logarithmic bias.
        is_b_keep_log_enabled: Keep logarithmic values.
        is_b_negative_bias_enabled: Negative bias.
    """
    pixinsight_frame_adapter.run_global_process(
        "GradientHDRComposition",
        dLogBias=logarithmic_bias_value,
        bKeepLog=is_b_keep_log_enabled,
        bNegativeBias=is_b_negative_bias_enabled,
        generateMask=False,
    )


PIXINSIGHT_GRADIENT_HDR_COMPOSITION_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightGradientHDRComposition",
    title={"en": "PixInsight Gradient HDR Composition", "zh": "PixInsight 梯度域 HDR 合成"},
    category={"en": "Integration", "zh": "叠加与归一化"},
    description={"en": "Combine aligned exposures in the gradient domain.", "zh": "对同尺寸、已配准的不同曝光图像执行梯度域 HDR 合成。"},
    search_aliases=["GradientHDRComposition"],
    inputs={"sequence": FrameInputDefinition(SEQUENCE_PATH_TYPE, {"en": "Sequence path", "zh": "序列路径"})},
    trial_policy="disabled",
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("d_log_bias", "Logarithmic bias", "对数偏移", -7.0, -10, 0, 0.1),
        create_process_control("b_keep_log", "Keep logarithmic values", "保持对数值", True),
        create_process_control("b_negative_bias", "Negative bias", "负偏移", False),
    ),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_gradient_hdr_composition_node,
)
