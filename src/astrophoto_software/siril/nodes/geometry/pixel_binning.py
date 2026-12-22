"""Bin FITS images by averaging or summing square pixel blocks with Siril."""

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Text,
    Toggle,
)

from ...arguments import boolean_value, ranged_integer

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

COEFFICIENT = Parameter.integer(
    "coefficient",
    label=Text("Coefficient", "合并倍率"),
    default=2,
    min=2,
    description=Text(
        "Integer factor applied along both axes; each block contains the factor squared pixels.",
        "沿两个轴应用的整数倍率；每个合并块包含该倍率平方个像素。",
    ),
)
SUM = Parameter.boolean(
    "sum",
    label=Text("Sum Pixels", "像素求和"),
    default=False,
    description=Text(
        "Sum pixels in each block instead of averaging them.",
        "对每个合并块内的像素求和，而不是求平均。",
    ),
)


def execute(ctx: NodeContext) -> None:
    coefficient = ranged_integer("coefficient", ctx[COEFFICIENT], minimum=2)
    sum_pixels = boolean_value("sum", ctx[SUM])
    width, height = ctx.geometry[IMAGE].original_size
    if width % coefficient != 0 or height % coefficient != 0:
        raise ValueError(f"Image width and height must be divisible by coefficient {coefficient}")
    ctx.output_sizes[RESULT] = (width // coefficient, height // coefficient)
    operation = ["binxy", str(coefficient)]
    if sum_pixels:
        operation.append("-sum")
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=tuple(operation),
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilPixelBinning",
    title=Text("Pixel Binning", "像素合并"),
    category=Text("Geometry", "几何处理"),
    description=Text(
        "Average or sum square pixel blocks with Siril; image width and height must be divisible by the coefficient.",
        "使用 Siril 对正方形像素块求平均或求和；图像宽和高都必须能被合并倍率整除。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(COEFFICIENT, SUM),
    components=(
        NumberField(COEFFICIENT),
        Toggle(SUM),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
