"""Bilateral denoise for FITS images."""

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Select,
    Slider,
    Text,
)

from ...environment import Pixels
from ...normalization import image_range, relative_value

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

SIGMA_COLOR = Parameter.float(
    "sigma_color",
    label=Text("Sigma Color", "色差尺度"),
    default=0.05,
    min=0.001,
    step=0.001,
    description=Text(
        "Lower to preserve edges. Relative mode scales this value by the input range.",
        "降低以保留边缘。相对模式按输入范围缩放该值。",
    ),
)
SIGMA_SPATIAL = Parameter.float(
    "sigma_spatial",
    label=Text("Sigma Spatial", "半径"),
    default=2.0,
    min=0.1,
    max=10.0,
    step=0.1,
    description=Text("Larger values affect broader structures.", "增大将影响更大结构。"),
)
STRENGTH = Parameter.float(
    "strength",
    label=Text("Strength", "强度"),
    default=0.5,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text("Zero preserves input, one fully smooths.", "零保留原图，一使用完整滤波结果。"),
)
SIGMA_COLOR_MODE = Parameter.choice(
    "sigma_color_mode",
    label=Text("Sigma Color Mode", "色差尺度模式"),
    default="relative",
    options=("relative", "physical", "estimated"),
    description=Text(
        "Interpret Sigma Color relative to the input range, in source pixel units, or estimate it from image noise.",
        "将色差尺度按输入范围比例、源像素单位解释，或根据图像噪声自动估计。",
    ),
)


def _estimate_noise_sigma(plane: np.ndarray) -> float:
    # Sample adjacent pairs, not differences between distant subsampled pixels.
    stride = max(1, int(np.ceil(np.sqrt(plane.size / 500_000))))
    vertical = plane[1::stride, ::stride] - plane[:-1:stride, ::stride]
    horizontal = plane[::stride, 1::stride] - plane[::stride, :-1:stride]
    differences = np.concatenate((vertical.ravel(), horizontal.ravel()))
    differences = differences[np.isfinite(differences)]
    if not differences.size:
        return 0.0
    return float(np.median(np.abs(differences)) / (0.6744897501960817 * np.sqrt(2.0)))


def process(
    pixels: Pixels,
    scale: float,
    sigma_color: float,
    sigma_spatial: float,
    strength: float,
    *,
    sigma_color_mode: str = "relative",
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    from skimage.restoration import denoise_bilateral

    if not strength:
        return pixels
    if sigma_color_mode == "relative":
        color_sigma = relative_value(sigma_color, input_range, delta=True)
    elif sigma_color_mode == "physical":
        color_sigma = sigma_color
    elif sigma_color_mode == "estimated":
        color_sigma = None
    else:
        raise ValueError(f"Unsupported sigma color mode: {sigma_color_mode}")
    if color_sigma is not None and color_sigma <= 0:
        raise ValueError("Bilateral denoise requires a positive sigma_color")

    def smooth(plane: np.ndarray) -> Pixels:
        current_sigma = _estimate_noise_sigma(plane) if color_sigma is None else color_sigma
        if current_sigma <= 0:
            return np.asarray(plane, dtype=np.float32)
        return np.asarray(
            denoise_bilateral(
                plane,
                sigma_color=current_sigma,
                sigma_spatial=sigma_spatial * scale,
                mode="reflect",
            ),
            dtype=np.float32,
        )

    filtered = smooth(pixels) if pixels.ndim == 2 else np.stack([smooth(channel) for channel in pixels])
    return np.asarray(pixels + strength * (filtered - pixels), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    bounds = image_range(ctx, IMAGE, pixels)
    filled, missing = ctx.env.fill_missing(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(
        filled,
        min(geometry.scale_x, geometry.scale_y),
        ctx[SIGMA_COLOR],
        ctx[SIGMA_SPATIAL],
        ctx[STRENGTH],
        sigma_color_mode=ctx[SIGMA_COLOR_MODE],
        input_range=bounds,
    )
    result[missing] = np.nan
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoBilateralDenoise",
    title=Text("Bilateral Denoise", "双边滤波降噪"),
    category=Text("Denoise", "降噪"),
    description=Text("Bilateral Denoise on FITS data.", "双边滤波降噪"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIGMA_COLOR, SIGMA_SPATIAL, STRENGTH, SIGMA_COLOR_MODE),
    components=(
        NumberField(SIGMA_COLOR, visible_when=(SIGMA_COLOR_MODE, ("relative", "physical"))),
        Slider(SIGMA_SPATIAL),
        Slider(STRENGTH),
        Select(SIGMA_COLOR_MODE, advanced=True, labels=(Text("Relative", "相对值"), Text("Physical", "物理值"), Text("Estimated", "自动估计"))),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
