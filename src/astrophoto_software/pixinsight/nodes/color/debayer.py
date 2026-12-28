"""Debayer a raw monochrome frame with an explicit CFA pattern."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, create_process_control


def run_pixinsight_debayer_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    cfa_pattern_value: Annotated[str, "cfa_pattern"],
    debayer_method_value: Annotated[str, "debayer_method"],
    fbdd_noise_reduction_value: Annotated[int, "fbdd_noise_reduction"],
) -> None:
    """Bind Debayer parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        cfa_pattern_value: CFA pattern.
        debayer_method_value: Method.
        fbdd_noise_reduction_value: FBDD noise reduction.
    """
    pixinsight_frame_adapter.run_view_process(
        "Debayer",
        cfaPattern={"RGGB": 1, "BGGR": 2, "GBRG": 3, "GRBG": 4, "GRGB": 5, "GBGR": 6, "RGBG": 7, "BGRG": 8}[cfa_pattern_value],
        debayerMethod={"Bilinear": 1, "VNG": 2}[debayer_method_value],
        fbddNoiseReduction=fbdd_noise_reduction_value,
        evaluateNoise=False,
        evaluateSignal=False,
        noGUIMessages=True,
    )


PIXINSIGHT_DEBAYER_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightDebayer",
    title={"en": "PixInsight Debayer", "zh": "PixInsight 去马赛克"},
    category={"en": "Color", "zh": "色彩"},
    description={"en": "Debayer a raw monochrome frame with an explicit CFA pattern.", "zh": "按指定的 CFA 排列将单色原始帧还原为 RGB。"},
    search_aliases=["Debayer"],
    inputs={
        "image": IMAGE_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control(
            "cfa_pattern",
            "CFA pattern",
            "滤色阵列",
            "RGGB",
            choice_option_values=("RGGB", "BGGR", "GBRG", "GRBG", "GRGB", "GBGR", "RGBG", "BGRG"),
        ),
        create_process_control("debayer_method", "Method", "插值方法", "VNG", choice_option_values=("Bilinear", "VNG")),
        create_process_control("fbdd_noise_reduction", "FBDD noise reduction", "FBDD 降噪等级", 0, 0, 2, 1),
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_debayer_node,
)
