"""Neutralize RGB background levels from multiple equal-weight sample regions."""

import numpy as np
from numpy.typing import NDArray

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    RegionsSelector,
    Select,
    Slider,
    Text,
)

from ...environment import Pixels
from .region_sampling import (
    AUTO_CONTROL,
    AUTO_FILTER,
    EXTRA_COMPONENTS,
    EXTRA_PARAMETERS,
    REGION_INDICATORS,
    REGION_OVERRIDES,
    measure,
    sampling_components,
    sampling_parameters,
)

IMAGE = Input.image("image", label=Text("Image", "图像"))
SAMPLE_REGIONS = Parameter.regions(
    "sample_regions",
    label=Text("Sample Regions", "采样区域"),
    relative_to=IMAGE,
    description=Text(
        "RGB background sampling boxes; at least one region is required.",
        "RGB 背景采样框；至少需要一个区域。",
    ),
)
AGGREGATE = Parameter.choice(
    "aggregate",
    label=Text("Region Aggregate", "区域聚合"),
    default="median",
    options=("median", "mean"),
    description=Text(
        "Statistic used to combine per-region levels with equal weight.",
        "等权合并各区域水平所用的统计方式。",
    ),
)
TARGET = Parameter.choice(
    "target",
    label=Text("Target", "目标"),
    default="median",
    options=("median", "mean", "minimum", "custom"),
    description=Text(
        "Move channel background levels toward their median, mean, minimum, or a custom value.",
        "将各通道背景水平移动到中值、均值、最小值或自定义值。",
    ),
)
CUSTOM_TARGET = Parameter.float(
    "custom_target",
    label=Text("Custom Target", "自定义目标"),
    default=0.0,
    step=0.01,
    description=Text(
        "Background level used when Target is custom.",
        "目标为自定义时使用的背景水平。",
    ),
)
STRENGTH = Parameter.float(
    "strength",
    label=Text("Strength", "强度"),
    default=1.0,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text(
        "Scale how far channel backgrounds move toward the target.",
        "缩放各通道背景向目标水平移动的程度。",
    ),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
VIEW = Preview(IMAGE, RESULT, default=IMAGE)


def aggregate_levels(levels: NDArray[np.float64], statistic: str = "median") -> NDArray[np.float64]:
    """Aggregate each RGB channel from its own valid regions with equal weight."""
    samples = np.asarray(levels, dtype=np.float64)
    if samples.ndim != 2 or samples.shape[1] != 3 or samples.shape[0] == 0:
        raise ValueError("Background Neutralization requires RGB sample levels")
    if np.isinf(samples).any():
        raise ValueError("Background Neutralization sample levels must be finite")
    valid = np.isfinite(samples)
    if not valid.any(axis=0).all():
        raise ValueError("Background Neutralization sample levels must have finite values for every channel")
    if statistic not in ("median", "mean"):
        raise ValueError(f"Unknown Background Neutralization aggregation: {statistic}")
    aggregated = np.empty(3, dtype=np.float64)
    for channel in range(3):
        values = samples[valid[:, channel], channel]
        aggregated[channel] = np.median(values) if statistic == "median" else np.mean(values, dtype=np.float64)
    return aggregated


def target_level(levels: NDArray[np.float64], target: str = "median", custom_target: float = 0.0) -> float:
    """Resolve the shared RGB background target."""
    values = np.asarray(levels, dtype=np.float64)
    if target == "median":
        return float(np.median(values))
    if target == "mean":
        return float(np.mean(values, dtype=np.float64))
    if target == "minimum":
        return float(np.min(values))
    if target == "custom":
        if not np.isfinite(custom_target):
            raise ValueError("Background Neutralization custom target must be finite")
        return float(custom_target)
    raise ValueError(f"Unknown Background Neutralization target: {target}")


def neutralize(
    pixels: Pixels,
    levels: NDArray[np.float64],
    statistic: str = "median",
    target: str = "median",
    custom_target: float = 0.0,
    strength: float = 1.0,
) -> Pixels:
    """Shift each RGB channel so its measured background matches a shared target."""
    image = np.asarray(pixels)
    if image.ndim != 3 or image.shape[0] != 3:
        raise ValueError("Background Neutralization requires an RGB image")
    if not np.isfinite(strength):
        raise ValueError("Background Neutralization strength must be finite")
    channel_levels = aggregate_levels(levels, statistic)
    shared = target_level(channel_levels, target, custom_target)
    shift = np.asarray(strength * (channel_levels - shared), dtype=np.float32)
    return np.asarray(image - shift[:, None, None], dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError("Background Neutralization requires an RGB image")
    _, levels = measure(ctx, IMAGE, SAMPLE_REGIONS, pixels, header)
    result = neutralize(
        pixels,
        levels,
        ctx[AGGREGATE],
        ctx[TARGET],
        ctx[CUSTOM_TARGET],
        ctx[STRENGTH],
    )
    ctx.checkpoint()
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoBackgroundNeutralization",
    title=Text("Background Neutralization", "背景中性化"),
    category=Text("Background", "背景处理"),
    description=Text(
        "Neutralize RGB background levels using equal-weight sample regions.",
        "按多个等权采样区域校平 RGB 背景水平。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(
        SAMPLE_REGIONS,
        AGGREGATE,
        TARGET,
        CUSTOM_TARGET,
        STRENGTH,
        *sampling_parameters,
        *EXTRA_PARAMETERS,
        AUTO_FILTER,
    ),
    components=(
        VIEW,
        RegionsSelector(VIEW, SAMPLE_REGIONS, overrides=REGION_OVERRIDES, auto_filter=AUTO_FILTER, indicators=REGION_INDICATORS),
        Select(AGGREGATE, labels=(Text("Median", "中位数"), Text("Mean", "均值")), segmented=True),
        Select(TARGET, labels=(Text("Median", "中位数"), Text("Mean", "均值"), Text("Minimum", "最小值"), Text("Custom", "自定义"))),
        NumberField(CUSTOM_TARGET, visible_when=(TARGET, ("custom",))),
        Slider(STRENGTH),
        *sampling_components,
        *EXTRA_COMPONENTS,
        AUTO_CONTROL,
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
