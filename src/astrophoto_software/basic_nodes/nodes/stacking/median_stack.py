"""Median integration of an ordered FITS sequence."""

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, Text

from ...environment import Pixels
from .options import NORMALIZATION, NORMALIZATION_CONTROLS, NORMALIZATION_PARAMETERS, REFERENCE_FRAME

FRAMES = Input.sequence("frames", label=Text("Frames", "序列"))
RESULT = Output.image("result", label=Text("Result", "结果"))
MIN_VALID_FRAMES = Parameter.integer(
    "min_valid_frames",
    label=Text("Min Valid Frames", "最低有效帧数"),
    default=1,
    min=1,
    step=1,
    description=Text(
        "Minimum finite samples required at each pixel; fewer valid frames leave the pixel invalid.",
        "每个像素所需的最少有效样本数；有效帧更少时该像素保持无效。",
    ),
)


def combine(block: np.ndarray, min_valid_frames: int = 1) -> tuple[Pixels, None]:
    if min_valid_frames < 1:
        raise ValueError("Median Stack requires at least one valid frame")
    valid = np.isfinite(block)
    data = np.ma.masked_invalid(block)
    result = np.asarray(np.ma.median(data, axis=0).filled(np.nan), dtype=np.float32)
    result[valid.sum(axis=0) < min_valid_frames] = np.nan
    return result, None


def execute(ctx: NodeContext) -> None:
    def integrate(block: np.ndarray) -> tuple[Pixels, None]:
        return combine(block, ctx[MIN_VALID_FRAMES])

    result, header = ctx.env.integrate(
        ctx[FRAMES],
        ctx.checkpoint,
        integrate,
        normalization=ctx[NORMALIZATION],
        reference_frame=ctx[REFERENCE_FRAME],
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMedianStack",
    title=Text("Median Stack", "中值叠加"),
    category=Text("Stacking", "叠加"),
    description=Text("Median Stack on FITS data.", "中值叠加"),
    inputs=(FRAMES,),
    outputs=(RESULT,),
    parameters=(MIN_VALID_FRAMES, *NORMALIZATION_PARAMETERS),
    components=(
        NumberField(MIN_VALID_FRAMES, advanced=True),
        *NORMALIZATION_CONTROLS,
        Preview(FRAMES, RESULT, default=RESULT),
    ),
    backend=execute,
)
