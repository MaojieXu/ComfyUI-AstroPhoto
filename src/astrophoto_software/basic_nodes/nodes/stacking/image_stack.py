"""Stack a FITS sequence using mean, median, or sigma-clipped mean."""

from math import isfinite
from typing import cast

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
from .sections import integrate

FRAMES = Input.sequence("frames", label=Text("Frames", "序列"))
RESULT = Output.image("result", label=Text("Result", "结果"))

METHOD = Parameter.choice(
    "method",
    label=Text("Method", "叠加方法"),
    default="sigma_clipped_mean",
    options=("mean", "median", "sigma_clipped_mean"),
    description=Text(
        "Combine finite samples at each pixel using the selected method.",
        "按所选方法合并每个像素的有限有效样本。",
    ),
)
SIGMA = Parameter.float(
    "sigma",
    label=Text("Sigma", "Sigma 阈值"),
    default=3.0,
    min=0.5,
    max=10.0,
    step=0.1,
    description=Text(
        "Symmetric clipping threshold in robust standard deviations.",
        "以稳健标准差为单位的对称剔除阈值。",
    ),
)

VIEW = Preview(FRAMES, RESULT, default=RESULT)
_SIGMA_ITERATIONS = 5


def combine(
    block: np.ndarray,
    method: str = "sigma_clipped_mean",
    sigma: float = 3.0,
) -> Pixels:
    if method not in METHOD.options:
        raise ValueError(f"Unsupported Image Stack method: {method}")
    valid = np.isfinite(block)

    if method == "mean":
        count = valid.sum(axis=0)
        total = np.where(valid, block, 0.0).sum(axis=0, dtype=np.float64)
        result = np.full(total.shape, np.nan, dtype=np.float64)
        np.divide(total, count, out=result, where=count > 0)
    elif method == "median":
        result = np.ma.median(np.ma.masked_invalid(block), axis=0).filled(np.nan)
    else:
        if not isfinite(sigma) or sigma <= 0.0:
            raise ValueError("Image Stack sigma must be finite and positive")
        from astropy.stats import SigmaClip  # type: ignore[import-untyped]

        clip = SigmaClip(
            sigma=sigma,
            maxiters=_SIGMA_ITERATIONS,
            cenfunc="median",
            stdfunc="mad_std",
        )
        data = cast(
            np.ma.MaskedArray,
            clip(np.ma.array(np.where(valid, block, 0.0), mask=~valid), axis=0),
        )
        result = data.mean(axis=0).filled(np.nan)

    return np.asarray(result, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    def combine_block(block: np.ndarray) -> Pixels:
        return combine(block, ctx[METHOD], ctx[SIGMA])

    result, header = integrate(ctx[FRAMES], ctx.checkpoint, combine_block)
    ctx.checkpoint()
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoImageStack",
    title=Text("Image Stack", "图像叠加"),
    category=Text("Registration & Stacking", "配准与叠加"),
    description=Text(
        "Stack aligned frames with mean, median, or sigma-clipped mean while ignoring invalid pixels.",
        "使用均值、中位数或 Sigma 剔除均值叠加已对齐帧，并忽略无效像素。",
    ),
    inputs=(FRAMES,),
    outputs=(RESULT,),
    parameters=(METHOD, SIGMA),
    components=(
        Select(
            METHOD,
            labels=(
                Text("Mean", "均值"),
                Text("Median", "中位数"),
                Text("Sigma Clipped Mean", "Sigma 剔除均值"),
            ),
            segmented=True,
        ),
        Slider(SIGMA, visible_when=(METHOD, ("sigma_clipped_mean",))),
        VIEW,
    ),
    backend=execute,
)
