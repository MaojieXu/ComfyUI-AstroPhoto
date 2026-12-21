"""Register a FITS image on a fixed reference star grid."""

from collections.abc import Callable
from typing import Any, cast

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
REFERENCE = Input.image("reference", label=Text("Reference", "参考图"))
RESULT = Output.image("result", label=Text("Result", "结果"))
MASK = Output.image("mask", label=Text("Mask", "无覆盖区域"), display_range=(0.0, 1.0))

MAX_CONTROL_POINTS = Parameter.integer(
    "max_control_points",
    label=Text("Max Control Points", "最多星点"),
    default=50,
    min=3,
    max=150,
    step=1,
    description=Text("Raise for dense fields.", "密集星场可增加匹配点。"),
)
DETECTION_SIGMA = Parameter.float(
    "detection_sigma",
    label=Text("Detection Sigma", "检测阈值"),
    default=5.0,
    min=1.0,
    max=20.0,
    step=0.1,
    description=Text("Lower to detect fainter stars.", "降低可检测暗星。"),
)
MIN_AREA = Parameter.integer(
    "min_area",
    label=Text("Min Area", "最小面积"),
    default=5,
    min=1,
    max=100,
    step=1,
    description=Text("Raise to ignore hot pixels.", "增大以忽略热像素。"),
)


def align(
    image: Pixels,
    reference: Pixels,
    scale: float,
    max_control_points: int,
    detection_sigma: float,
    min_area: int,
) -> tuple[Pixels, Pixels]:
    import astroalign as aa

    register: Callable[..., tuple[Any, Any]] = cast(Callable[..., tuple[Any, Any]], aa.register)
    if image.ndim != reference.ndim:
        raise ValueError(f"Star Alignment needs matching channel counts: {image.shape} vs {reference.shape}")
    moving = np.moveaxis(image, 0, -1) if image.ndim == 3 else image
    fixed = np.moveaxis(reference, 0, -1) if reference.ndim == 3 else reference
    try:
        registered, mask = register(
            np.ascontiguousarray(moving),
            np.ascontiguousarray(fixed),
            fill_value=np.nan,
            max_control_points=max_control_points,
            detection_sigma=detection_sigma,
            min_area=max(1, round(min_area * scale**2)),
        )
    except (ValueError, aa.MaxIterError) as exc:
        raise ValueError(f"Star Alignment failed matching stars at {detection_sigma} sigma: {exc}") from exc
    result = np.moveaxis(registered, -1, 0) if image.ndim == 3 else registered
    return np.asarray(result, dtype=np.float32), np.asarray(mask, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    image, image_header = ctx.env.load(ctx[IMAGE])
    reference, reference_header = ctx.env.load(ctx[REFERENCE])
    geometry = ctx.geometry[IMAGE]
    result, mask = align(
        image,
        reference,
        min(geometry.scale_x, geometry.scale_y),
        ctx[MAX_CONTROL_POINTS],
        ctx[DETECTION_SIGMA],
        ctx[MIN_AREA],
    )
    ctx.output_sizes[RESULT] = ctx.output_sizes[MASK] = ctx.geometry[REFERENCE].original_size
    output_header = ctx.env.grid_header(image_header, reference=reference_header)
    mask_header = output_header.copy()
    mask_header.pop("BUNIT", None)
    if mask.ndim == 2:
        mask_header.pop("CTYPE3", None)
    ctx.checkpoint()
    ctx.env.save(result, output_header, ctx.output_path(RESULT))
    ctx.env.save(mask, mask_header, ctx.output_path(MASK))


NODE = NodeDefinition(
    node_id="AstroPhotoStarAlignment",
    title=Text("Star Alignment", "星点对齐"),
    category=Text("Registration", "配准"),
    description=Text("Star Alignment on FITS data.", "星点对齐"),
    inputs=(IMAGE, REFERENCE),
    outputs=(RESULT, MASK),
    parameters=(MAX_CONTROL_POINTS, DETECTION_SIGMA, MIN_AREA),
    components=(
        Slider(MAX_CONTROL_POINTS),
        Slider(DETECTION_SIGMA),
        Slider(MIN_AREA),
        Preview(IMAGE, REFERENCE, RESULT, MASK, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
