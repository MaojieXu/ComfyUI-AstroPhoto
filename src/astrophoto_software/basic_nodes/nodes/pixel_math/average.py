"""Average every FITS frame in an input sequence."""

from functools import partial

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Text, Toggle

from ...environment import Pixels

FRAMES = Input.sequence("frames", label=Text("Frames", "序列"))
RESULT = Output.image("result", label=Text("Result", "结果"))
IGNORE_INVALID = Parameter.boolean(
    "ignore_invalid",
    label=Text("Ignore Invalid", "忽略无效像素"),
    default=False,
    description=Text(
        "Average only finite values at each pixel; pixels with no valid values remain invalid.",
        "每个像素仅对有限有效值求平均；没有有效值的像素保持无效。",
    ),
)


def combine(block: np.ndarray, ignore_invalid: bool = False) -> tuple[Pixels, None]:
    if ignore_invalid:
        valid = np.isfinite(block)
        count = valid.sum(axis=0)
        total = np.where(valid, block, 0.0).sum(axis=0, dtype=np.float64)
        mean = np.full(total.shape, np.nan, dtype=np.float64)
        np.divide(total, count, out=mean, where=count > 0)
    else:
        mean = block.mean(axis=0, dtype=np.float64)
    return np.asarray(mean, dtype=np.float32), None


def execute(ctx: NodeContext) -> None:
    result, header = ctx.env.integrate(
        ctx[FRAMES],
        ctx.checkpoint,
        partial(combine, ignore_invalid=ctx[IGNORE_INVALID]),
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAverage",
    title=Text("Average", "均值叠加"),
    category=Text("Pixel Math", "像素运算"),
    description=Text("Average the FITS frames in an input sequence.", "对输入序列中的 FITS 帧逐像素求平均。"),
    inputs=(FRAMES,),
    outputs=(RESULT,),
    parameters=(IGNORE_INVALID,),
    components=(Toggle(IGNORE_INVALID), Preview(FRAMES, RESULT, default=RESULT)),
    backend=execute,
)
