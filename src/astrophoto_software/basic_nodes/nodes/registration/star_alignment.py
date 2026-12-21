"""Register a FITS image on a fixed reference star grid."""

from collections.abc import Callable
from typing import Any, cast

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    RectSelector,
    Select,
    Slider,
    Text,
)

from astrophoto.node_sdk.fits import matrix_rect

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
FILL_POLICY = Parameter.choice(
    "fill_policy",
    label=Text("Edge Fill", "边缘填充"),
    default="nan",
    options=("nan", "zero", "median"),
    description=Text(
        "Fill uncovered edge pixels with NaN, zero, or the median value.",
        "使用 NaN、零或中位数填充无覆盖的边缘像素。",
    ),
)
DETECTION_REGION = Parameter.rect(
    "detection_region",
    label=Text("Detection Region", "检测区域"),
    relative_to=REFERENCE,
    description=Text(
        "Restrict reference star detection to this region; empty uses the full frame.",
        "将参考图星点检测限制在此区域；留空使用整幅图像。",
    ),
)
VIEW = Preview(IMAGE, REFERENCE, RESULT, MASK, default=RESULT)


def _fill_value(policy: str) -> float | None:
    if policy == "nan":
        return float("nan")
    if policy == "zero":
        return 0.0
    if policy == "median":
        return None
    raise ValueError(f"Unknown Star Alignment fill policy: {policy}")


def align(
    image: Pixels,
    reference: Pixels,
    scale: float,
    max_control_points: int,
    detection_sigma: float,
    min_area: int,
    fill_policy: str = "nan",
    detection_region: tuple[int, int, int, int] | None = None,
) -> tuple[Pixels, Pixels]:
    import astroalign as aa

    register: Callable[..., tuple[Any, Any]] = cast(Callable[..., tuple[Any, Any]], aa.register)
    fill_value = _fill_value(fill_policy)
    if image.ndim != reference.ndim:
        raise ValueError(f"Star Alignment needs matching channel counts: {image.shape} vs {reference.shape}")
    moving = np.ascontiguousarray(np.moveaxis(image, 0, -1) if image.ndim == 3 else image)
    fixed = np.ascontiguousarray(np.moveaxis(reference, 0, -1) if reference.ndim == 3 else reference)
    region = None
    if detection_region is not None:
        x, y, width, height = detection_region
        fixed_height, fixed_width = fixed.shape[:2]
        if width <= 0 or height <= 0 or x < 0 or y < 0 or x + width > fixed_width or y + height > fixed_height:
            raise ValueError(f"Star Alignment detection region {detection_region} outside {fixed_width}x{fixed_height}")
        region = np.ascontiguousarray(fixed[y : y + height, x : x + width])
    try:
        if detection_region is None:
            registered, mask = register(
                moving,
                fixed,
                fill_value=fill_value,
                max_control_points=max_control_points,
                detection_sigma=detection_sigma,
                min_area=max(1, round(min_area * scale**2)),
            )
        else:
            find_transform: Callable[..., tuple[Any, Any]] = cast(Callable[..., tuple[Any, Any]], aa.find_transform)
            apply_transform: Callable[..., tuple[Any, Any]] = cast(Callable[..., tuple[Any, Any]], aa.apply_transform)
            transform, _ = find_transform(
                moving,
                region,
                max_control_points=max_control_points,
                detection_sigma=detection_sigma,
                min_area=max(1, round(min_area * scale**2)),
            )
            matrix = np.asarray(transform.params, dtype=np.float64).copy()
            matrix[0, 2] += x
            matrix[1, 2] += y
            transform.params = matrix
            registered, mask = apply_transform(transform, moving, fixed, fill_value=fill_value)
    except (ValueError, aa.MaxIterError) as exc:
        raise ValueError(f"Star Alignment failed matching stars at {detection_sigma} sigma: {exc}") from exc
    if fill_policy == "median":
        # astroalign 2.6.2 uses the source median as warp cval; make masked pixels exact.
        registered[mask] = np.median(moving)
    result = np.moveaxis(registered, -1, 0) if image.ndim == 3 else registered
    return np.asarray(result, dtype=np.float32), np.asarray(mask, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    image, image_header = ctx.env.load(ctx[IMAGE])
    reference, reference_header = ctx.env.load(ctx[REFERENCE])
    geometry = ctx.geometry[IMAGE]
    detection_region = matrix_rect(ctx[DETECTION_REGION], reference.shape[-2], reference_header)
    result, mask = align(
        image,
        reference,
        min(geometry.scale_x, geometry.scale_y),
        ctx[MAX_CONTROL_POINTS],
        ctx[DETECTION_SIGMA],
        ctx[MIN_AREA],
        ctx[FILL_POLICY],
        detection_region,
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
    parameters=(MAX_CONTROL_POINTS, DETECTION_SIGMA, MIN_AREA, FILL_POLICY, DETECTION_REGION),
    components=(
        Slider(MAX_CONTROL_POINTS),
        Slider(DETECTION_SIGMA),
        Slider(MIN_AREA),
        Select(FILL_POLICY, advanced=True, labels=(Text("NaN", "无效值"), Text("Zero", "零值"), Text("Median", "中位数"))),
        VIEW,
        RectSelector(VIEW, DETECTION_REGION),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
