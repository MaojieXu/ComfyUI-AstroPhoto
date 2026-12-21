"""Asinh Stretch for FITS images."""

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
    Slider,
    Text,
    Toggle,
)

from ... import normalization
from ...environment import Pixels
from .controls import (
    BLACK_POINT,
    HIGHLIGHT_PROTECTION,
    MANUAL_HIGH,
    MANUAL_LOW,
    MIDTONE,
    PERCENTILE_HIGH,
    PERCENTILE_LOW,
    RANGE_CONTROL,
    RANGE_MODE,
    WHITE_POINT,
    clip01,
    finish_curve,
    remap,
)

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

STRENGTH = Parameter.float(
    "strength",
    label=Text("Stretch Strength", "拉伸强度"),
    default=10.0,
    min=0.1,
    max=100.0,
    step=0.1,
    description=Text(
        "Increase to brighten faint details. Input pixels are normalized to [0, 1] before stretching.",
        "增大强度可提亮暗部细节。拉伸前会将输入像素归一化到 [0, 1]。",
    ),
)
LUMINANCE_MODE = Parameter.boolean(
    "luminance_mode",
    label=Text("Luminance Mode", "亮度模式"),
    default=False,
    description=Text(
        "Stretch weighted luminance and scale RGB channels to preserve color.",
        "拉伸加权亮度并缩放 RGB 通道以保持颜色。",
    ),
)
LINKED_RANGE = Parameter.boolean(
    "linked_range",
    label=Text("Linked Range", "范围联动"),
    default=True,
    description=Text(
        "Share RGB bounds. Off uses channel extrema in input mode or channel percentiles. Manual and luminance modes stay linked.",
        "开启时 RGB 共用范围。关闭后按通道取极值或百分位。手动范围和亮度模式始终联动。",
    ),
)


def process(
    x: Pixels,
    strength: float,
    *,
    black_point: float = 0.0,
    white_point: float = 1.0,
    midtone: float = 0.5,
    highlight_protection: float = 0.0,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    if not np.isfinite(strength) or strength <= 0.0:
        raise ValueError("Asinh Stretch requires positive strength")
    normalized = remap(normalization.normalize(x, input_range), black_point, white_point)
    np.maximum(normalized, 0.0, out=normalized)
    normalized *= strength
    np.arcsinh(normalized, out=normalized)
    normalized /= np.float32(np.arcsinh(strength))
    return finish_curve(normalized, highlight_protection, midtone)


def _luminance(pixels: Pixels) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Luminance mode requires three RGB planes, received {pixels.shape}")
    return np.asarray(pixels[0] * 0.2126 + pixels[1] * 0.7152 + pixels[2] * 0.0722, dtype=np.float32)


def _luminance_result(
    ctx: NodeContext,
    pixels: Pixels,
    input_range: tuple[float, float],
) -> Pixels:
    luminance = _luminance(pixels)
    stretched = _render(ctx, luminance, input_range)
    scale = np.zeros_like(luminance, dtype=np.float32)
    np.divide(stretched, luminance, out=scale, where=luminance > 0.0)
    return clip01(pixels * scale)


def _input_range(
    ctx: NodeContext,
    pixels: Pixels,
    channel: int | None = None,
) -> tuple[float, float]:
    return normalization.image_range(
        ctx,
        IMAGE,
        pixels,
        ctx[RANGE_MODE],
        lower=ctx[PERCENTILE_LOW],
        upper=ctx[PERCENTILE_HIGH],
        manual=(ctx[MANUAL_LOW], ctx[MANUAL_HIGH]),
        channel=channel,
    )


def _render(ctx: NodeContext, pixels: Pixels, input_range: tuple[float, float]) -> Pixels:
    return process(
        pixels,
        ctx[STRENGTH],
        black_point=ctx[BLACK_POINT],
        white_point=ctx[WHITE_POINT],
        midtone=ctx[MIDTONE],
        highlight_protection=ctx[HIGHLIGHT_PROTECTION],
        input_range=input_range,
    )


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    if ctx[LUMINANCE_MODE] and pixels.ndim == 3 and pixels.shape[0] == 3:
        result = _luminance_result(ctx, pixels, _input_range(ctx, pixels))
    elif not ctx[LINKED_RANGE] and pixels.ndim == 3 and pixels.shape[0] > 1 and not ctx[LUMINANCE_MODE]:
        result = np.stack(
            [
                _render(
                    ctx,
                    pixels[channel],
                    _input_range(ctx, pixels[channel], channel),
                )
                for channel in range(pixels.shape[0])
            ],
            axis=0,
        )
    else:
        result = _render(ctx, pixels, _input_range(ctx, pixels))
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAsinhStretch",
    title=Text("Asinh Stretch", "反双曲正弦拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text("Apply Asinh Stretch to FITS pixels.", "对 FITS 图像进行反双曲正弦拉伸。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(
        STRENGTH,
        BLACK_POINT,
        MIDTONE,
        WHITE_POINT,
        HIGHLIGHT_PROTECTION,
        LUMINANCE_MODE,
        LINKED_RANGE,
        RANGE_MODE,
        PERCENTILE_LOW,
        PERCENTILE_HIGH,
        MANUAL_LOW,
        MANUAL_HIGH,
    ),
    components=(
        Slider(STRENGTH),
        Slider(BLACK_POINT),
        Slider(MIDTONE),
        Slider(WHITE_POINT),
        Slider(HIGHLIGHT_PROTECTION, advanced=True),
        Toggle(LUMINANCE_MODE, advanced=True),
        Toggle(LINKED_RANGE, advanced=True),
        RANGE_CONTROL,
        NumberField(PERCENTILE_LOW, advanced=True, visible_when=(RANGE_MODE, ("percentile",))),
        NumberField(PERCENTILE_HIGH, advanced=True, visible_when=(RANGE_MODE, ("percentile",))),
        NumberField(MANUAL_LOW, advanced=True, visible_when=(RANGE_MODE, ("manual",))),
        NumberField(MANUAL_HIGH, advanced=True, visible_when=(RANGE_MODE, ("manual",))),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
