"""Apply an arithmetic operation to two FITS images."""

import numpy as np

from astrophoto.nodes import Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Select, load_i18n

from ...environment import Pixels

node_locale_catalog = load_i18n(__file__)

LEFT = Input.image("left", label=node_locale_catalog.inputs.left)
RIGHT = Input.image("right", label=node_locale_catalog.inputs.right)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)
OPERATIONS = ("add", "subtract", "multiply", "divide")
OPERATION = Parameter.choice(
    "operation",
    localized_help_record=node_locale_catalog.parameters.operation,
    default="add",
    options=OPERATIONS,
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
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(LEFT, RIGHT),
    outputs=(RESULT,),
    parameters=(OPERATION,),
    components=(
        Select(OPERATION, segmented=True),
        Preview(LEFT, RIGHT, RESULT, default=RESULT),
    ),
    backend=execute,
)
