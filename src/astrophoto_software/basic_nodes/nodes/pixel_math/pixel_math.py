"""Apply an arithmetic operation with a constant."""

import numpy as np

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Select,
    load_i18n,
)

from ...environment import Pixels

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)
OPERATIONS = ("add", "subtract", "multiply", "divide")
OPERATION = Parameter.choice(
    "operation",
    localized_help_record=node_locale_catalog.parameters.operation,
    default="multiply",
    options=OPERATIONS,
)
CONSTANT = Parameter.float(
    "constant",
    localized_help_record=node_locale_catalog.parameters.constant,
    default=1.0,
    step=0.1,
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
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(OPERATION, CONSTANT),
    components=(
        Select(OPERATION, segmented=True),
        NumberField(CONSTANT),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
