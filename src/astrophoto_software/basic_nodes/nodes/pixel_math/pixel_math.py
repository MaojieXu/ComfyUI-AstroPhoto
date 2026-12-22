"""Apply an arithmetic operation with a constant."""

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Select,
    Text,
)

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))
OPERATIONS = ("add", "subtract", "multiply", "divide")
OPERATION = Parameter.choice(
    "operation",
    label=Text("Operation", "运算"),
    default="multiply",
    options=OPERATIONS,
    description=Text("Arithmetic operation applied with the constant.", "与常数执行的算术运算。"),
)
CONSTANT = Parameter.float(
    "constant",
    label=Text("Constant", "常数"),
    default=1.0,
    step=0.1,
    description=Text("Constant operand applied to every pixel.", "应用于每个像素的常数操作数。"),
)


def process(pixels: Pixels, operation: str = "multiply", constant: float = 1.0) -> Pixels:
    pixels = np.asarray(pixels, dtype=np.float32)
    if operation == "add":
        result = np.add(pixels, constant)
    elif operation == "subtract":
        result = np.subtract(pixels, constant)
    elif operation == "multiply":
        result = np.multiply(pixels, constant)
    elif operation == "divide":
        if constant == 0.0:
            return np.full(pixels.shape, np.nan, dtype=np.float32)
        with np.errstate(divide="ignore", invalid="ignore"):
            result = np.divide(pixels, constant)
    else:
        raise ValueError(f"Unsupported pixel operation: {operation}")
    return np.asarray(result, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, ctx[OPERATION], ctx[CONSTANT])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoPixelMath",
    title=Text("Pixel Math", "像素运算"),
    category=Text("Channels & Math", "通道与运算"),
    description=Text(
        "Apply addition, subtraction, multiplication, or division by a constant to every pixel.",
        "对每个像素执行与常数的加、减、乘或除运算。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(OPERATION, CONSTANT),
    components=(
        Select(
            OPERATION,
            labels=(Text("Add", "加"), Text("Subtract", "减"), Text("Multiply", "乘"), Text("Divide", "除")),
            segmented=True,
        ),
        NumberField(CONSTANT),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
