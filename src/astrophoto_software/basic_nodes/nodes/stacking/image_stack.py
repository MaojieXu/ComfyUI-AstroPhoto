"""Stack a FITS sequence using mean, median, or sigma-clipped mean."""

from math import isfinite
from typing import cast

import numpy as np

from astrophoto.nodes import (
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Select,
    Slider,
    load_i18n,
)

from ...environment import Pixels
from .sections import integrate

node_locale_catalog = load_i18n(__file__)

FRAMES = Input.sequence("frames", label=node_locale_catalog.inputs.frames)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

METHOD = Parameter.choice(
    "method",
    localized_help_record=node_locale_catalog.parameters.method,
    default="sigma_clipped_mean",
    options=("mean", "median", "sigma_clipped_mean"),
)
SIGMA = Parameter.float(
    "sigma",
    localized_help_record=node_locale_catalog.parameters.sigma,
    default=3.0,
    min=0.5,
    max=10.0,
    step=0.1,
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
        from astropy.stats import SigmaClip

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
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(FRAMES,),
    outputs=(RESULT,),
    parameters=(METHOD, SIGMA),
    components=(
        Select(METHOD, segmented=True),
        Slider(SIGMA, visible_when=(METHOD, ("sigma_clipped_mean",))),
        VIEW,
    ),
    backend=execute,
)
