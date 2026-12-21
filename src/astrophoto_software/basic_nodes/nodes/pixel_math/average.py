"""Average every FITS frame in an input sequence."""

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, Output, Preview, Text

from ...environment import Pixels

FRAMES = Input.sequence("frames", label=Text("Frames", "序列"))
RESULT = Output.image("result", label=Text("Result", "结果"))


def combine(block: np.ndarray) -> tuple[Pixels, None]:
    mean = block.mean(axis=0, dtype=np.float64)
    return np.asarray(mean, dtype=np.float32), None


def execute(ctx: NodeContext) -> None:
    result, header = ctx.env.integrate(ctx[FRAMES], ctx.checkpoint, combine)
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAverage",
    title=Text("Average", "均值叠加"),
    category=Text("Pixel Math", "像素运算"),
    description=Text("Average the FITS frames in an input sequence.", "对输入序列中的 FITS 帧逐像素求平均。"),
    inputs=(FRAMES,),
    outputs=(RESULT,),
    components=(Preview(FRAMES, RESULT, default=RESULT),),
    backend=execute,
)
