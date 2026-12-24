"""Development-only FITS examples for the SDK geometry selectors."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from astrophoto.nodes import (
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    PointsSelector,
    Preview,
    RectSelector,
    SoftwareBundle,
    Text,
)

type Pixels = NDArray[np.number[Any]]


_read: Callable[[Path], tuple[Pixels, Header]] = partial(fits.getdata, header=True)
_write: Callable[[Path, Pixels, Header], None] = fits.writeto

_image = Input.image("image", label=Text("Image", "图像"))
_result = Output.image("result", label=Text("Result", "结果"))
_area = Parameter.rect("area", label=Text("Crop area", "裁剪区域"), relative_to=_image)
_samples = Parameter.points("sample_points", label=Text("Sample points", "采样点"), relative_to=_image)
_crop_preview = Preview(_image, _result)
_points_preview = Preview(_image, _result)


def _top_down(header: Header) -> bool:
    """Check whether FITS storage rows follow display order."""
    return "ROWORDER" in header and str(header["ROWORDER"]).strip().upper() == "TOP-DOWN"


def _crop(ctx: NodeContext) -> None:
    """Select the requested rectangle in source row order."""
    pixels, header = _read(ctx[_image])
    area = ctx[_area]
    if area is not None:
        x, y, width, height = area
        # The selector uses display rows, while CRPIX follows the stored FITS axes.
        row = y if _top_down(header) else pixels.shape[-2] - y - height
        pixels = pixels[..., row : row + height, x : x + width]
        for key, offset in (("CRPIX1", x), ("CRPIX2", row)):
            if key in header:
                header[key] = float(header[key]) - offset
    _write(ctx.output_path(_result), pixels, header)


def _subtract_points(ctx: NodeContext) -> None:
    """Apply the fixture transform at the selected image coordinates."""
    pixels, header = _read(ctx[_image])
    points = ctx[_samples]
    if points:
        columns, rows = zip(*points, strict=True)
        if not _top_down(header):
            rows = tuple(pixels.shape[-2] - 1 - row for row in rows)
        mean = pixels[..., rows, columns].mean(axis=-1)
        pixels = pixels - mean[..., None, None]
    _write(ctx.output_path(_result), pixels, header)


geometry_examples = SoftwareBundle(
    id="sdk_geometry",
    name=Text("SDK", "SDK"),
    description=Text("Development geometry examples", "开发几何示例"),
    nodes=(
        NodeDefinition(
            "AstroPhotoSdkCrop",
            Text("SDK Crop", "SDK 裁剪"),
            (_result,),
            _crop,
            description=Text("Keep the selected rectangle.", "保留所选矩形区域。"),
            inputs=(_image,),
            parameters=(_area,),
            components=(_crop_preview, RectSelector(_crop_preview, _area, crop_output=_result)),
        ),
        NodeDefinition(
            "AstroPhotoSdkPoints",
            Text("SDK Subtract Sample Mean", "SDK 减去采样均值"),
            (_result,),
            _subtract_points,
            description=Text("Subtract the selected sample mean from each channel.", "从每个通道减去该通道的采样点均值。"),
            inputs=(_image,),
            parameters=(_samples,),
            components=(_points_preview, PointsSelector(_points_preview, _samples)),
        ),
    ),
)
