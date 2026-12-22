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
    Preview,
    Text,
)

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "图像"))
REFERENCE = Input.image("reference", label=Text("Reference", "参考图"))
RESULT = Output.image("result", label=Text("Result", "结果"))
VIEW = Preview(IMAGE, REFERENCE, RESULT, default=RESULT)


def _masked_luminance(pixels: Pixels) -> np.ma.MaskedArray:
    finite = np.isfinite(pixels)
    if pixels.ndim == 3:
        invalid = ~finite.all(axis=-1)
        luminance = np.mean(np.where(finite, pixels, 0.0), axis=-1, dtype=np.float64)
    else:
        invalid = ~finite
        luminance = np.where(finite, pixels, 0.0)
    return np.ma.MaskedArray(np.asarray(luminance, dtype=np.float32), mask=invalid, copy=False)


def align(image: Pixels, reference: Pixels) -> Pixels:
    import astroalign as aa  # type: ignore[import-untyped]

    if image.ndim != reference.ndim or image.ndim not in (2, 3) or (image.ndim == 3 and (image.shape[0] != 3 or reference.shape[0] != 3)):
        raise ValueError(f"Star Alignment needs matching grayscale or RGB images: {image.shape} vs {reference.shape}")
    moving = np.moveaxis(image, 0, -1) if image.ndim == 3 else image
    fixed = np.moveaxis(reference, 0, -1) if reference.ndim == 3 else reference
    moving_luminance = _masked_luminance(moving)
    fixed_luminance = _masked_luminance(fixed)
    find_transform: Callable[..., tuple[Any, Any]] = cast(Callable[..., tuple[Any, Any]], aa.find_transform)
    apply_transform: Callable[..., tuple[Any, Any]] = cast(Callable[..., tuple[Any, Any]], aa.apply_transform)
    try:
        transform, _ = find_transform(moving_luminance, fixed_luminance)
    except (ValueError, aa.MaxIterError) as exc:
        raise ValueError(f"Star Alignment failed matching stars: {exc}") from exc

    target = fixed_luminance.data
    planes = (moving,) if image.ndim == 2 else tuple(moving[..., channel] for channel in range(3))
    aligned_planes: list[Pixels] = []
    for plane in planes:
        finite = np.isfinite(plane)
        safe = np.where(finite, plane, 0.0).astype(np.float32, copy=False)
        masked = np.ma.MaskedArray(safe, mask=~finite, copy=False)
        aligned, _ = apply_transform(
            transform,
            masked,
            target,
            fill_value=float("nan"),
            propagate_mask=True,
        )
        aligned_planes.append(np.asarray(aligned, dtype=np.float32))

    result = np.stack(aligned_planes, axis=0) if image.ndim == 3 else aligned_planes[0]
    return result


def execute(ctx: NodeContext) -> None:
    image, image_header = ctx.env.load(ctx[IMAGE])
    reference, reference_header = ctx.env.load(ctx[REFERENCE])
    require_debayered(image_header)
    require_debayered(reference_header)
    result = align(image, reference)
    ctx.output_sizes[RESULT] = ctx.geometry[REFERENCE].original_size
    output_header = ctx.env.grid_header(image_header, reference=reference_header)
    ctx.checkpoint()
    ctx.env.save(result, output_header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoStarAlignmentV2",
    title=Text("Star Alignment", "星点对齐"),
    category=Text("Registration & Stacking", "配准与叠加"),
    description=Text(
        "Align grayscale or RGB images to a reference with astroalign defaults; uncovered and invalid pixels become NaN.",
        "使用 astroalign 默认设置将灰度或 RGB 图像对齐到参考图；无覆盖及无效像素设为 NaN。",
    ),
    inputs=(IMAGE, REFERENCE),
    outputs=(RESULT,),
    parameters=(),
    components=(VIEW,),
    execution=Batch(IMAGE),
    backend=execute,
)
