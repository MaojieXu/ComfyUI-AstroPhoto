"""Apply an arithmetic operation to two FITS images."""

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Select, Text

from ...environment import Pixels

LEFT = Input.image("left", label=Text("Left", "左图"))
RIGHT = Input.image("right", label=Text("Right", "右图"))
RESULT = Output.image("result", label=Text("Result", "结果"))
OPERATIONS = ("add", "subtract", "multiply", "divide")
OPERATION = Parameter.choice(
    "operation",
    label=Text("Operation", "运算"),
    default="add",
    options=OPERATIONS,
    description=Text("Arithmetic operation applied to the two images.", "对两张图像执行的算术运算。"),
)


def process(left: Pixels, right: Pixels, operation: str = "add") -> Pixels:
    left_pixels = np.asarray(left, dtype=np.float32)
    right_pixels = np.asarray(right, dtype=np.float32)
    if left_pixels.shape == right_pixels.shape:
        output_shape = left_pixels.shape
    elif left_pixels.ndim == 3 and left_pixels.shape[0] == 3 and right_pixels.shape == left_pixels.shape[1:]:
        right_pixels = right_pixels[np.newaxis, ...]
        output_shape = left_pixels.shape
    elif right_pixels.ndim == 3 and right_pixels.shape[0] == 3 and left_pixels.shape == right_pixels.shape[1:]:
        left_pixels = left_pixels[np.newaxis, ...]
        output_shape = right_pixels.shape
    else:
        raise ValueError(
            f"Image Math requires matching shapes or RGB with an equal-sized monochrome image, received {left.shape} and {right.shape}"
        )

    if operation == "add":
        result = np.add(left_pixels, right_pixels)
    elif operation == "subtract":
        result = np.subtract(left_pixels, right_pixels)
    elif operation == "multiply":
        result = np.multiply(left_pixels, right_pixels)
    elif operation == "divide":
        result = np.full(output_shape, np.nan, dtype=np.float32)
        with np.errstate(divide="ignore", invalid="ignore"):
            np.divide(left_pixels, right_pixels, out=result, where=right_pixels != 0.0)
    else:
        raise ValueError(f"Unsupported image operation: {operation}")
    return np.asarray(result, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    left, left_header = ctx.env.load(ctx[LEFT])
    right, right_header = ctx.env.load(ctx[RIGHT])
    result = process(left, right, ctx[OPERATION])
    header = left_header if result.shape == left.shape else right_header
    if result.ndim == 3:
        header["CTYPE3"] = "RGB"
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoImageMath",
    title=Text("Image Math", "图像运算"),
    category=Text("Channels & Math", "通道与运算"),
    description=Text(
        "Apply addition, subtraction, multiplication, or division to two images.",
        "对两张图像执行加、减、乘或除运算。",
    ),
    inputs=(LEFT, RIGHT),
    outputs=(RESULT,),
    parameters=(OPERATION,),
    components=(
        Select(
            OPERATION,
            labels=(Text("Add", "加"), Text("Subtract", "减"), Text("Multiply", "乘"), Text("Divide", "除")),
            segmented=True,
        ),
        Preview(LEFT, RIGHT, RESULT, default=RESULT),
    ),
    backend=execute,
)
