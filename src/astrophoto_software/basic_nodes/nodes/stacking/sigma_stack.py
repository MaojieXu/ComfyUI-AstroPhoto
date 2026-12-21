"""Integrate an ordered FITS sequence with asymmetric sigma rejection."""

from typing import cast

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

FRAMES = Input.sequence("frames", label=Text("Frames", "序列"))
RESULT = Output.image("result", label=Text("Result", "结果"))
REJECTION_MAP = Output.image(
    "rejection_map",
    label=Text("Rejection Map", "剔除比例"),
    display_range=(0.0, 1.0),
)

SIGMA_LOW = Parameter.float(
    "sigma_low",
    label=Text("Sigma Low", "下限"),
    default=3.0,
    min=0.5,
    max=10.0,
    step=0.1,
    description=Text("Lower to reject dark outliers.", "降低以剔除偏暗样本。"),
)
SIGMA_HIGH = Parameter.float(
    "sigma_high",
    label=Text("Sigma High", "上限"),
    default=3.0,
    min=0.5,
    max=10.0,
    step=0.1,
    description=Text("Lower to reject bright outliers.", "降低以剔除偏亮样本。"),
)
MAX_ITERATIONS = Parameter.integer(
    "max_iterations",
    label=Text("Max Iterations", "迭代次数"),
    default=5,
    min=1,
    max=20,
    step=1,
    description=Text("Limit repeated rejection.", "控制重复剔除次数。"),
)


def combine(
    block: np.ndarray,
    sigma_low: float,
    sigma_high: float,
    max_iterations: int,
) -> tuple[Pixels, Pixels]:
    from astropy.stats import SigmaClip

    clip = SigmaClip(sigma_lower=sigma_low, sigma_upper=sigma_high, maxiters=max_iterations, stdfunc="mad_std")
    valid = np.isfinite(block)
    count = valid.sum(axis=0)
    data = cast(
        np.ma.MaskedArray,
        (clip(block, axis=0) if valid.all() else clip(np.ma.array(np.where(valid, block, 0.0), mask=~valid), axis=0)),
    )
    fraction = np.divide(
        count - data.count(axis=0),
        count,
        out=np.full(count.shape, np.nan, dtype=np.float64),
        where=count > 0,
    )
    result = data.mean(axis=0).filled(np.nan)
    return np.asarray(result, dtype=np.float32), np.asarray(fraction, dtype=np.float32)


def execute(ctx: NodeContext) -> None:

    def integrate(block: np.ndarray) -> tuple[Pixels, Pixels]:
        return combine(block, ctx[SIGMA_LOW], ctx[SIGMA_HIGH], ctx[MAX_ITERATIONS])

    outputs, header = ctx.env.integrate(ctx[FRAMES], ctx.checkpoint, integrate, rejection=True)
    result, rejection = outputs
    result_header = header.copy()
    rejection_header = header.copy()
    rejection_header.pop("BUNIT", None)
    if rejection.ndim == 2:
        rejection_header.pop("CTYPE3", None)
    ctx.checkpoint()
    ctx.env.save(result, result_header, ctx.output_path(RESULT))
    ctx.env.save(rejection, rejection_header, ctx.output_path(REJECTION_MAP))


NODE = NodeDefinition(
    node_id="AstroPhotoSigmaClippingStack",
    title=Text("Sigma Clipping Stack", "Sigma 剔除叠加"),
    category=Text("Stacking", "叠加"),
    description=Text("Sigma Clipping Stack on FITS data.", "Sigma 剔除叠加"),
    inputs=(FRAMES,),
    outputs=(RESULT, REJECTION_MAP),
    parameters=(SIGMA_LOW, SIGMA_HIGH, MAX_ITERATIONS),
    components=(
        Slider(SIGMA_LOW),
        Slider(SIGMA_HIGH),
        Slider(MAX_ITERATIONS),
        Preview(FRAMES, RESULT, REJECTION_MAP, default=RESULT),
    ),
    backend=execute,
)
