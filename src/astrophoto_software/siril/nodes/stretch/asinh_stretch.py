"""Asinh stretch FITS images with Siril."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Select,
    Slider,
    Text,
    Toggle,
)

from ...adapter.arguments import boolean_value, choice_value, ranged_number

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"), display_range=(0.0, 1.0))

CLIP_MODES = ("rgbblend", "clip", "rescale", "globalrescale")
STRETCH = Parameter.float(
    "stretch",
    label=Text("Stretch", "拉伸强度"),
    default=10.0,
    min=1.0,
    max=1000.0,
    step=0.1,
    description=Text(
        "Strength of the inverse hyperbolic sine stretch.",
        "反双曲正弦拉伸的强度。",
    ),
)
OFFSET = Parameter.float(
    "offset",
    label=Text("Black Point Offset", "黑点偏移"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text(
        "Normalized offset applied to the black point.",
        "以归一化像素值表示的黑点偏移量。",
    ),
)
HUMAN = Parameter.boolean(
    "human",
    label=Text("Human-weighted Luminance", "人眼加权亮度"),
    default=False,
    description=Text(
        "Use human-weighted luminance for color images.",
        "在彩色图像上使用人眼加权亮度。",
    ),
)
CLIP_MODE = Parameter.choice(
    "clipmode",
    label=Text("Highlight Handling", "高光处理"),
    default="rgbblend",
    options=CLIP_MODES,
    description=Text(
        "How color values above the display range are handled.",
        "如何处理超出显示范围的彩色像素值。",
    ),
)


def build_operation(stretch: float, offset: float, human: bool, clipmode: str) -> tuple[str, ...]:
    stretch_value = ranged_number("stretch", stretch, minimum=1.0, maximum=1000.0)
    offset_value = ranged_number("offset", offset, minimum=0.0, maximum=1.0)
    human_value = boolean_value("human", human)
    clipmode_value = choice_value("clip mode", clipmode, CLIP_MODES)
    operation = ["asinh"]
    if human_value:
        operation.append("-human")
    operation.extend((repr(stretch_value), repr(offset_value), f"-clipmode={clipmode_value}"))
    return tuple(operation)


def execute(ctx: NodeContext) -> None:
    operation = build_operation(
        ctx[STRETCH],
        ctx[OFFSET],
        ctx[HUMAN],
        ctx[CLIP_MODE],
    )
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilAsinhStretch",
    title=Text("Asinh Stretch", "反双曲正弦拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Stretch FITS images with Siril's inverse hyperbolic sine transform.",
        "使用 Siril 的反双曲正弦变换拉伸 FITS 图像。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(STRETCH, OFFSET, HUMAN, CLIP_MODE),
    components=(
        Slider(STRETCH),
        Slider(OFFSET),
        Toggle(HUMAN),
        Select(
            CLIP_MODE,
            labels=(
                Text("RGB Blend", "RGB 混合"),
                Text("Clip", "截断"),
                Text("Rescale", "重缩放"),
                Text("Global Rescale", "全局重缩放"),
            ),
        ),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
