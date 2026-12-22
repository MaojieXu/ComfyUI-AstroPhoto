"""Filter FITS image detail with a spatial median kernel."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Select, Text

from ...environment import Pixels, require_debayered, require_finite

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

SIZE = Parameter.choice(
    "size",
    label=Text("Size", "窗口大小"),
    default="3",
    options=("3", "5", "7"),
    description=Text("Odd spatial window size.", "空间滤波窗口的奇数尺寸。"),
)


def process(pixels: Pixels, size: int, scale: float = 1.0) -> Pixels:
    from scipy.ndimage import median_filter  # type: ignore[import-untyped]

    radius = (size - 1) // 2
    scaled_radius = max(1, round(radius * scale))
    kernel_size = 2 * scaled_radius + 1
    filtered = median_filter(pixels, size=kernel_size, axes=(-2, -1))
    return np.asarray(filtered, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    require_finite(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(pixels, int(ctx[SIZE]), min(geometry.scale_x, geometry.scale_y))
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMedianFilter",
    title=Text("Median Filter", "中值滤波"),
    category=Text("Detail", "细节处理"),
    description=Text(
        "Replace each pixel with the median of its spatial neighborhood.",
        "用空间邻域的中值替换每个像素。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIZE,),
    components=(
        Select(SIZE, labels=(Text("3", "3"), Text("5", "5"), Text("7", "7"))),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
