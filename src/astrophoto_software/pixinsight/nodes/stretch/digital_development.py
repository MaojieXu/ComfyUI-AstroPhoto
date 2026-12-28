"""Compress the dynamic range using digital development."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_digital_development_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    development_offset_value: Annotated[float, "a"],
    native_b_value: Annotated[float, "b"],
    smoothing_sigma_value: Annotated[float, "sigma"],
    native_m0_value: Annotated[str, "m0"],
    native_m1_value: Annotated[str, "m1"],
    native_m2_value: Annotated[str, "m2"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind DigitalDevelopment parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        development_offset_value: Parameter A.
        native_b_value: Parameter B.
        smoothing_sigma_value: Smoothing sigma.
        native_m0_value: R source.
        native_m1_value: G source.
        native_m2_value: B source.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "DigitalDevelopment",
        is_mask_inverted=is_mask_inverted,
        a=development_offset_value,
        b=native_b_value,
        sigma=smoothing_sigma_value,
        m0={"Red": 0, "Green": 1, "Blue": 2, "Luminance": 3}[native_m0_value],
        m1={"Red": 0, "Green": 1, "Blue": 2, "Luminance": 3}[native_m1_value],
        m2={"Red": 0, "Green": 1, "Blue": 2, "Luminance": 3}[native_m2_value],
    )


PIXINSIGHT_DIGITAL_DEVELOPMENT_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightDigitalDevelopment",
    title={"en": "PixInsight Digital Development", "zh": "PixInsight 数字显影"},
    category={"en": "Stretch", "zh": "拉伸"},
    description={"en": "Compress the dynamic range using digital development.", "zh": "使用数字显影压缩动态范围。"},
    search_aliases=["DigitalDevelopment", "DDP"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("a", "Parameter A", "显影参数 A", 0.75, 0, 1, 0.001),
        create_process_control("b", "Parameter B", "显影参数 B", 0.1, 0, 1, 0.001),
        create_process_control("sigma", "Smoothing sigma", "平滑半径", 0.0, 0, 100, 0.1),
        create_process_control("m0", "R source", "R 来源", "Luminance", choice_option_values=("Red", "Green", "Blue", "Luminance")),
        create_process_control("m1", "G source", "G 来源", "Luminance", choice_option_values=("Red", "Green", "Blue", "Luminance")),
        create_process_control("m2", "B source", "B 来源", "Luminance", choice_option_values=("Red", "Green", "Blue", "Luminance")),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="none"),
    execute=run_pixinsight_digital_development_node,
)
