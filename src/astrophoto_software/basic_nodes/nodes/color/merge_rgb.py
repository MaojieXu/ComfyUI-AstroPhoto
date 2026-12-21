"""Combine three monochrome FITS planes into one RGB image."""

import numpy as np

from astrophoto.node_sdk import (
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Slider,
    Text,
    Toggle,
)

from ... import normalization
from ...environment import Pixels

RED = Input.image("red", label=Text("Red", "红"))
GREEN = Input.image("green", label=Text("Green", "绿"))
BLUE = Input.image("blue", label=Text("Blue", "蓝"))

RED_WEIGHT = Parameter.float(
    "red_weight",
    label=Text("Red Weight", "红权重"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Weight applied to the red channel.", "应用于红色通道的权重。"),
)
GREEN_WEIGHT = Parameter.float(
    "green_weight",
    label=Text("Green Weight", "绿权重"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Weight applied to the green channel.", "应用于绿色通道的权重。"),
)
BLUE_WEIGHT = Parameter.float(
    "blue_weight",
    label=Text("Blue Weight", "蓝权重"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Weight applied to the blue channel.", "应用于蓝色通道的权重。"),
)
MATCH_CHANNELS = Parameter.boolean(
    "match_channels",
    label=Text("Match Channels", "匹配通道"),
    default=False,
    description=Text(
        "Map each channel's min-max range to the red channel's min-max range before weighting.",
        "加权前将各通道的最小最大范围映射到红通道的最小最大范围。",
    ),
)


def _matched_display_range(ctx: NodeContext) -> tuple[float, float] | None:
    if not ctx[MATCH_CHANNELS]:
        return None
    bounds = ctx.input_ranges.get(RED)
    if bounds is None:
        return None
    low, high = bounds
    weights = (ctx[RED_WEIGHT], ctx[GREEN_WEIGHT], ctx[BLUE_WEIGHT])
    channel_ranges = [((low * weight, high * weight) if weight else (0.0, 0.0)) for weight in weights]
    display_low = min(channel_low for channel_low, _ in channel_ranges)
    display_high = max(channel_high for _, channel_high in channel_ranges)
    return (display_low, display_high) if display_low < display_high else None


RESULT = Output.image("result", label=Text("RGB", "RGB"), display_range=_matched_display_range)


def process(
    red: Pixels,
    green: Pixels,
    blue: Pixels,
    red_weight: float = 1.0,
    green_weight: float = 1.0,
    blue_weight: float = 1.0,
    *,
    match_channels: bool = False,
    channel_ranges: tuple[tuple[float, float], ...] | None = None,
) -> Pixels:
    channels: tuple[Pixels, Pixels, Pixels] = (red, green, blue)
    rgb = np.empty((3, *red.shape), dtype=np.float32)
    for label, pixels in zip("RGB", channels, strict=True):
        if pixels.ndim != 2:
            raise ValueError(f"Merge RGB: {label} requires a monochrome image, got shape {pixels.shape}")
        if pixels.shape != red.shape:
            raise ValueError(f"Merge RGB: {label} shape {pixels.shape} differs from R {red.shape}")

    ranges: tuple[tuple[float, float], ...] | None = None
    if match_channels:
        ranges = channel_ranges
        if ranges is None:
            ranges = tuple(normalization.resolve_range(source, None) for source in channels)
    weights: tuple[float, float, float] = (red_weight, green_weight, blue_weight)
    target_low, target_high = ranges[0] if ranges is not None else (0.0, 1.0)
    for index, (source, weight) in enumerate(zip(channels, weights, strict=True)):
        rgb[index] = source
        if ranges is not None:
            low, high = ranges[index]
            if (low, high) != (target_low, target_high):
                output = rgb[index]
                output -= low
                output *= (target_high - target_low) / (high - low)
                output += target_low
        if weight != 1.0:
            rgb[index] *= weight
    return rgb


def execute(ctx: NodeContext) -> None:
    sizes = {field.id: ctx.geometry[field].original_size for field in (RED, GREEN, BLUE)}
    if len(set(sizes.values())) != 1:
        raise ValueError(f"Merge RGB: original channel dimensions differ: {sizes}")
    red, header = ctx.env.load(ctx[RED])
    green, _ = ctx.env.load(ctx[GREEN])
    blue, _ = ctx.env.load(ctx[BLUE])
    match_channels = ctx[MATCH_CHANNELS]
    channel_ranges: tuple[tuple[float, float], ...] | None = None
    if match_channels:
        channel_ranges = (
            normalization.image_range(ctx, RED, red, mode="minmax"),
            normalization.image_range(ctx, GREEN, green, mode="minmax"),
            normalization.image_range(ctx, BLUE, blue, mode="minmax"),
        )
        ctx.input_ranges[RED] = channel_ranges[0]
    rgb = process(
        red,
        green,
        blue,
        ctx[RED_WEIGHT],
        ctx[GREEN_WEIGHT],
        ctx[BLUE_WEIGHT],
        match_channels=match_channels,
        channel_ranges=channel_ranges,
    )
    for key in ("FILTER", "BAYERPAT", "XBAYROFF", "YBAYROFF"):
        header.pop(key, None)
    header["CTYPE3"] = "RGB"
    ctx.env.save(rgb, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMergeRGB",
    title=Text("Merge RGB", "合并 RGB"),
    category=Text("Color", "色彩处理"),
    description=Text(
        "Combine three aligned monochrome FITS images with optional channel weights and range matching.",
        "按红、绿、蓝顺序合并三张已对齐的单色 FITS，可选通道权重和范围匹配。",
    ),
    inputs=(RED, GREEN, BLUE),
    outputs=(RESULT,),
    parameters=(RED_WEIGHT, GREEN_WEIGHT, BLUE_WEIGHT, MATCH_CHANNELS),
    components=(
        Slider(RED_WEIGHT),
        Slider(GREEN_WEIGHT),
        Slider(BLUE_WEIGHT),
        Toggle(MATCH_CHANNELS, advanced=True),
        Preview(RED, GREEN, BLUE, RESULT, default=RESULT),
    ),
    backend=execute,
)
