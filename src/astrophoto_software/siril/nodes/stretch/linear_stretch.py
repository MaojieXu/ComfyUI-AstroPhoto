"""Linearly stretch FITS images with Siril."""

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
RESULT = Output.image("result", label=Text("Result", "结果"), display_range=(0.0, 1.0))

CLIP_MODES = ("rgbblend", "clip", "rescale", "globalrescale")
BLACKPOINT = Parameter.float(
    "blackpoint",
    label=Text("Black Point", "黑点"),
    default=0.0,
    min=0.0,
    max=0.99,
    step=0.001,
    description=Text(
        "New black point used for the linear stretch.",
        "线性拉伸使用的新黑点。",
    ),
)
SATURATION = Parameter.boolean(
    "saturation",
    label=Text("Stretch Saturation", "拉伸饱和度"),
    default=False,
    description=Text(
        "Apply the linear stretch to the saturation channel of a three-channel RGB image.",
        "将线性拉伸应用于三通道 RGB 图像的饱和度通道。",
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


def build_operation(blackpoint: float, saturation: bool, clipmode: str) -> tuple[str, ...]:
    blackpoint_value = ranged_number("blackpoint", blackpoint, minimum=0.0, maximum=0.99)
    saturation_value = boolean_value("saturation", saturation)
    clipmode_value = choice_value("clip mode", clipmode, CLIP_MODES)
    operation = ["linstretch", f"-BP={repr(blackpoint_value)}"]
    if saturation_value:
        operation.append("-sat")
    operation.append(f"-clipmode={clipmode_value}")
    return tuple(operation)


def _require_rgb_image(path: Path) -> None:
    with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        image = first_image(hdus)
        shape = tuple(image.shape)
    if len(shape) != 3 or shape[0] != 3:
        raise ValueError("saturation requires a three-channel RGB image")


def execute(ctx: NodeContext) -> None:
    blackpoint = ctx[BLACKPOINT]
    saturation = ctx[SATURATION]
    clipmode = ctx[CLIP_MODE]
    operation = build_operation(blackpoint, saturation, clipmode)
    if saturation:
        _require_rgb_image(ctx[IMAGE])
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilLinearStretch",
    title=Text("Linear Stretch", "线性拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Linearly stretch FITS images from a new black point with Siril.",
        "使用 Siril 从新的黑点对 FITS 图像进行线性拉伸。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(BLACKPOINT, SATURATION, CLIP_MODE),
    components=(
        Slider(BLACKPOINT),
        Toggle(SATURATION),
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
