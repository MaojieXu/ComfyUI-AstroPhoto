"""Generate or blend procedural simplex noise."""

from typing import Annotated

from astrophoto.nodes import BatchExecutionPolicy, FramePreviewPolicy, create_frame_definition

from ...adapter.driver import PixInsightFrameAdapter
from ..controls import IMAGE_INPUT_PORT, IMAGE_OUTPUT_PORT, INVERT_MASK_PARAMETER, MASK_INPUT_PORT, create_process_control


def run_pixinsight_simplex_noise_node(
    pixinsight_frame_adapter: PixInsightFrameAdapter,
    noise_blend_amount: Annotated[float, "amount"],
    noise_scale_value: Annotated[int, "scale"],
    offset_x_value: Annotated[int, "offset_x"],
    offset_y_value: Annotated[int, "offset_y"],
    noise_combination_operator: Annotated[str, "operator"],
    is_mask_inverted: Annotated[bool, "invert_mask"],
) -> None:
    """Bind SimplexNoise parameters without reading pixel arrays.

    Args:
        pixinsight_frame_adapter: Current frame and leased sources.
        noise_blend_amount: Amount.
        noise_scale_value: Scale.
        offset_x_value: Horizontal offset.
        offset_y_value: Vertical offset.
        noise_combination_operator: Operator.
        is_mask_inverted: Reverse the optional protection mask.
    """
    pixinsight_frame_adapter.run_view_process(
        "SimplexNoise",
        is_mask_inverted=is_mask_inverted,
        amount=noise_blend_amount,
        scale=noise_scale_value,
        offsetX=offset_x_value,
        offsetY=offset_y_value,
        operator={
            "Copy": 0,
            "Add": 1,
            "Sub": 2,
            "Mul": 3,
            "Div": 4,
            "Pow": 5,
            "Dif": 6,
            "Screen": 7,
            "Or": 8,
            "And": 9,
            "Xor": 10,
            "Nor": 11,
            "Nand": 12,
            "Xnor": 13,
        }[noise_combination_operator],
    )


PIXINSIGHT_SIMPLEX_NOISE_NODE_DEFINITION = create_frame_definition(
    id="AstroPhotoPixInsightSimplexNoise",
    title={"en": "PixInsight Simplex Noise", "zh": "PixInsight 单纯形噪声"},
    category={"en": "Image processing", "zh": "图像处理"},
    description={"en": "Generate or blend procedural simplex noise.", "zh": "生成单纯形噪声或混合到原图。"},
    search_aliases=["SimplexNoise"],
    inputs={
        "image": IMAGE_INPUT_PORT,
        "mask": MASK_INPUT_PORT,
    },
    outputs={"image": IMAGE_OUTPUT_PORT},
    parameters=(
        create_process_control("amount", "Amount", "强度", 1.0, 0, 1, 0.01),
        create_process_control("scale", "Scale", "尺度", 100, 1, 10000, 1),
        create_process_control("offset_x", "Horizontal offset", "水平偏移", 0, 0, 100000, 1),
        create_process_control("offset_y", "Vertical offset", "垂直偏移", 0, 0, 100000, 1),
        create_process_control(
            "operator",
            "Operator",
            "操作",
            "Copy",
            choice_option_values=("Copy", "Add", "Sub", "Mul", "Div", "Pow", "Dif", "Screen", "Or", "And", "Xor", "Nor", "Nand", "Xnor"),
        ),
        INVERT_MASK_PARAMETER,
    ),
    batch_execution_policy=BatchExecutionPolicy("image"),
    preview=FramePreviewPolicy(preview_stretch_mode="normal"),
    execute=run_pixinsight_simplex_noise_node,
)
