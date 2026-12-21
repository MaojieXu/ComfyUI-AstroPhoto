"""Median integration of an ordered FITS sequence."""

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, Output, Preview, Text

from ...environment import Pixels

FRAMES = Input.sequence("frames", label=Text("Frames", "序列"))
RESULT = Output.image("result", label=Text("Result", "结果"))


def combine(block: np.ndarray) -> tuple[Pixels, None]:
    data = np.ma.masked_invalid(block)
    return np.asarray(np.ma.median(data, axis=0).filled(np.nan), dtype=np.float32), None


def execute(ctx: NodeContext) -> None:
    result, header = ctx.env.integrate(ctx[FRAMES], ctx.checkpoint, combine)
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMedianStack",
    title=Text("Median Stack", "中值叠加"),
    category=Text("Stacking", "叠加"),
    description=Text("Median Stack on FITS data.", "中值叠加"),
    inputs=(FRAMES,),
    outputs=(RESULT,),
    components=(Preview(FRAMES, RESULT, default=RESULT),),
    backend=execute,
)
