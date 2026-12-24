"""Remove green tint from RGB FITS images with Siril."""

from pathlib import Path

from astropy.io import fits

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
from astrophoto.nodes.fits.images import first_image

from ...adapter.arguments import boolean_value, choice_value, ranged_number

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

PROTECTION_METHODS = (
    "average_neutral",
    "maximum_neutral",
    "maximum_mask",
    "additive_mask",
)
MASK_PROTECTION_METHODS = ("maximum_mask", "additive_mask")
PROTECTION_TYPES = {
    "average_neutral": 0,
    "maximum_neutral": 1,
    "maximum_mask": 2,
    "additive_mask": 3,
}

PRESERVE_LIGHTNESS = Parameter.boolean(
    "preserve_lightness",
    label=Text("Preserve Lightness", "保留明度"),
    default=True,
    description=Text(
        "Preserve image lightness while replacing green with a mix of red and blue.",
        "用红蓝混合替代绿色时保留图像明度。",
    ),
)
PROTECTION = Parameter.choice(
    "protection",
    label=Text("Protection Method", "保护方法"),
    default="average_neutral",
    options=PROTECTION_METHODS,
    description=Text(
        "Method used to determine how excessive green is replaced.",
        "用于确定过量绿色如何被替代的方法。",
    ),
)
AMOUNT = Parameter.float(
    "amount",
    label=Text("Amount", "强度"),
    default=1.0,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text(
        "Strength used only by the maximum mask and additive mask methods.",
        "仅最大蒙版与加性蒙版方法使用的强度。",
    ),
)


def build_operation(
    preserve_lightness: bool,
    protection: str,
    amount: float,
) -> tuple[str, ...]:
    preserve = boolean_value("preserve lightness", preserve_lightness)
    method = choice_value("protection method", protection, PROTECTION_METHODS)
    amount_value = ranged_number("amount", amount, minimum=0.0, maximum=1.0)
    operation = ["rmgreen"]
    if not preserve:
        operation.append("-nopreserve")
    operation.append(str(PROTECTION_TYPES[method]))
    if method in MASK_PROTECTION_METHODS:
        operation.append(repr(amount_value))
    return tuple(operation)


def require_rgb_image(path: Path) -> None:
    with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        shape = tuple(first_image(hdus).shape)
    if len(shape) != 3 or shape[0] != 3:
        raise ValueError("Remove Green Noise requires a three-channel RGB FITS image")


def execute(ctx: NodeContext) -> None:
    operation = build_operation(
        ctx[PRESERVE_LIGHTNESS],
        ctx[PROTECTION],
        ctx[AMOUNT],
    )
    require_rgb_image(ctx[IMAGE])
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilRemoveGreenNoise",
    title=Text("Remove Green Noise", "去除绿色噪声"),
    category=Text("Color", "色彩"),
    description=Text(
        "Remove green tint from three-channel RGB images. Siril warns that this tool is "
        "designed for stretched, non-linear images and is best used after color balance "
        "and background correction.",
        "去除三通道 RGB 图像中的绿色偏色。Siril 警告此工具面向已拉伸的非线性图像，最好在色彩平衡和背景处理后使用。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(PRESERVE_LIGHTNESS, PROTECTION, AMOUNT),
    components=(
        Toggle(PRESERVE_LIGHTNESS),
        Select(
            PROTECTION,
            labels=(
                Text("Average Neutral", "平均中性"),
                Text("Maximum Neutral", "最大中性"),
                Text("Maximum Mask", "最大蒙版"),
                Text("Additive Mask", "加性蒙版"),
            ),
        ),
        Slider(
            AMOUNT,
            visible_when=(PROTECTION, MASK_PROTECTION_METHODS),
        ),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
