"""Integrate an ordered FITS sequence with asymmetric sigma rejection."""

from typing import Any, cast

import numpy as np

from astrophoto.node_sdk import (
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Select,
    Slider,
    Text,
)

from ...environment import Pixels
from .options import NORMALIZATION, NORMALIZATION_CONTROLS, NORMALIZATION_PARAMETERS, REFERENCE_FRAME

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
CENTER_ESTIMATOR = Parameter.choice(
    "center_estimator",
    label=Text("Center Estimator", "中心估计"),
    default="median",
    options=("median", "mean"),
    description=Text(
        "Statistic used to estimate each pixel's center during sigma clipping.",
        "Sigma 剔除时用于估计每个像素中心值的统计量。",
    ),
)
DEVIATION_ESTIMATOR = Parameter.choice(
    "deviation_estimator",
    label=Text("Deviation Estimator", "偏差估计"),
    default="mad_std",
    options=("mad_std", "std"),
    description=Text(
        "Statistic used to estimate each pixel's deviation during sigma clipping.",
        "Sigma 剔除时用于估计每个像素偏差的统计量。",
    ),
)


def combine(
    block: np.ndarray,
    sigma_low: float,
    sigma_high: float,
    max_iterations: int,
    center_estimator: str = "median",
    deviation_estimator: str = "mad_std",
) -> tuple[Pixels, Pixels]:
    from astropy.stats import SigmaClip

    if center_estimator not in ("median", "mean"):
        raise ValueError(f"Unsupported center estimator: {center_estimator}")
    if deviation_estimator not in ("mad_std", "std"):
        raise ValueError(f"Unsupported deviation estimator: {deviation_estimator}")
    clip = SigmaClip(
        sigma_lower=sigma_low,
        sigma_upper=sigma_high,
        maxiters=max_iterations,
        cenfunc=cast(Any, center_estimator),
        stdfunc=cast(Any, deviation_estimator),
    )
    valid = np.isfinite(block)
    count = valid.sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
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
        return combine(
            block,
            ctx[SIGMA_LOW],
            ctx[SIGMA_HIGH],
            ctx[MAX_ITERATIONS],
            ctx[CENTER_ESTIMATOR],
            ctx[DEVIATION_ESTIMATOR],
        )

    outputs, header = ctx.env.integrate(
        ctx[FRAMES],
        ctx.checkpoint,
        integrate,
        rejection=True,
        normalization=ctx[NORMALIZATION],
        reference_frame=ctx[REFERENCE_FRAME],
    )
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
    parameters=(
        SIGMA_LOW,
        SIGMA_HIGH,
        MAX_ITERATIONS,
        CENTER_ESTIMATOR,
        DEVIATION_ESTIMATOR,
        *NORMALIZATION_PARAMETERS,
    ),
    components=(
        Slider(SIGMA_LOW),
        Slider(SIGMA_HIGH),
        Slider(MAX_ITERATIONS),
        Select(CENTER_ESTIMATOR, advanced=True, labels=(Text("Median", "中位数"), Text("Mean", "均值")), segmented=True),
        Select(DEVIATION_ESTIMATOR, advanced=True, labels=(Text("MAD σ", "MAD 标准差"), Text("Std. dev.", "标准差")), segmented=True),
        *NORMALIZATION_CONTROLS,
        Preview(FRAMES, RESULT, REJECTION_MAP, default=RESULT),
    ),
    backend=execute,
)
