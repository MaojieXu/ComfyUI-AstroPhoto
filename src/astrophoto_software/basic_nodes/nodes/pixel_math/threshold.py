"""Threshold a FITS image and optionally retain passing values."""

import numpy as np

from astrophoto.node_sdk import (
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

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
LEVEL = Parameter.float(
    "level",
    label=Text("Level", "阈值"),
    default=0.5,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text("Select pixels above this value.", "选择高于该阈值的像素。"),
)
MODE = Parameter.choice(
    "mode",
    label=Text("Mode", "模式"),
    default="binary",
    options=("binary", "keep"),
    description=Text("Write a binary mask or keep passing pixel values.", "输出二值掩膜或保留通过筛选的像素值。"),
)
INCLUSIVE = Parameter.boolean(
    "inclusive",
    label=Text("Inclusive", "包含等于阈值的像素"),
    default=True,
    description=Text("Include pixels equal to the threshold.", "包含等于阈值的像素。"),
)
RESULT = Output.image(
    "result",
    label=Text("Result", "结果"),
    display_range=lambda ctx: (0.0, 1.0) if ctx[MODE] == "binary" else None,
)


def process(pixels: Pixels, level: float, mode: str, inclusive: bool) -> Pixels:
    selected = pixels >= level if inclusive else pixels > level
    result = pixels * selected if mode == "keep" else selected.astype(np.float32)
    return np.asarray(result, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, level=ctx[LEVEL], mode=ctx[MODE], inclusive=ctx[INCLUSIVE])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoThreshold",
    title=Text("Threshold", "阈值处理"),
    category=Text("Pixel Math", "像素运算"),
    description=Text("Apply a threshold to a FITS image.", "按阈值筛选图像像素。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(LEVEL, MODE, INCLUSIVE),
    components=(
        Slider(LEVEL),
        Select(MODE),
        Toggle(INCLUSIVE),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    backend=execute,
)
