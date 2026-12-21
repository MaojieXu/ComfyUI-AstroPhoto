"""Log Stretch for FITS images."""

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
    finish_curve,
    remap,
)

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

STRENGTH = Parameter.float(
    "strength",
    label=Text("Strength", "强度"),
    default=10.0,
    min=0.1,
    max=100,
    step=0.1,
    description=Text("Increase to lift shadows after range normalization.", "提高以在范围归一化后提亮暗部。"),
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
    import numpy as np

    if not np.isfinite(strength) or strength <= 0.0:
        raise ValueError("Log Stretch requires positive strength")
    normalized = remap(normalization.normalize(x, input_range), black_point, white_point)
    np.maximum(normalized, 0.0, out=normalized)
    normalized *= strength
    np.log1p(normalized, out=normalized)
    normalized /= np.float32(np.log1p(strength))
    return finish_curve(normalized, highlight_protection, midtone)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(
        pixels,
        strength=ctx[STRENGTH],
        black_point=ctx[BLACK_POINT],
        white_point=ctx[WHITE_POINT],
        midtone=ctx[MIDTONE],
        highlight_protection=ctx[HIGHLIGHT_PROTECTION],
        input_range=normalization.image_range(
            ctx,
            IMAGE,
            pixels,
            ctx[RANGE_MODE],
            lower=ctx[PERCENTILE_LOW],
            upper=ctx[PERCENTILE_HIGH],
            manual=(ctx[MANUAL_LOW], ctx[MANUAL_HIGH]),
        ),
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoLogStretch",
    title=Text("Log Stretch", "对数拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text("Apply Log Stretch to FITS pixels.", "对 FITS 图像进行对数拉伸。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(
        STRENGTH,
        BLACK_POINT,
        WHITE_POINT,
        MIDTONE,
        HIGHLIGHT_PROTECTION,
        RANGE_MODE,
        PERCENTILE_LOW,
        PERCENTILE_HIGH,
        MANUAL_LOW,
        MANUAL_HIGH,
    ),
    components=(
        Slider(STRENGTH),
        Slider(BLACK_POINT),
        Slider(WHITE_POINT),
        Slider(MIDTONE),
        Slider(HIGHLIGHT_PROTECTION, advanced=True),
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
