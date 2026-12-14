"""Turn a display request into the PNG a node widget receives."""

from dataclasses import dataclass
from io import BytesIO
from typing import Literal

from ...core.config import DEFAULT_PREVIEW_LONGEST_EDGE
from ...core.errors import StorageError
from .stretch import ChannelStretch, DisplayStretch, render_preview_png

Mode = Literal["none", "normal", "strong"]
VIEW_EDGE = DEFAULT_PREVIEW_LONGEST_EDGE
FACTORS = (1, 2, 4, 8, 16)
BACKGROUND_TARGETS = {"normal": 0.25, "strong": 0.75}


@dataclass(frozen=True, slots=True)
class DisplayRequest:
    """Display-only settings shared by every preview entry point."""

    mode: Mode = "normal"
    factor: int | None = None
    linked: bool = True

    def __post_init__(self):
        if self.mode not in {"none", "normal", "strong"}:
            raise StorageError("INVALID_REQUEST", "Unknown preview stretch mode")
        if self.factor is not None and self.factor not in FACTORS:
            raise StorageError("INVALID_PREVIEW_RESOLUTION")

    @property
    def auto_stretch(self) -> bool:
        return self.mode != "none"

    @property
    def background_target(self) -> float:
        return BACKGROUND_TARGETS.get(self.mode, 0.25)


def render_source(path, request: DisplayRequest, *, checkpoint=None) -> tuple[bytes, DisplayStretch]:
    """Render a source FITS, reducing linear samples before the display statistics."""
    return render_preview_png(
        path,
        resize_factor=request.factor or 1,
        longest_edge=DEFAULT_PREVIEW_LONGEST_EDGE if request.factor is None else None,
        linked=request.linked,
        auto_stretch=request.auto_stretch,
        background_target=request.background_target,
        resize_before_stretch=True,
        checkpoint=checkpoint,
    )


def render_cached(path, request: DisplayRequest, *, checkpoint=None) -> tuple[bytes, DisplayStretch]:
    """Render the reduced linear file owned by the file preview cache."""
    return render_preview_png(
        path,
        linked=request.linked,
        auto_stretch=request.auto_stretch,
        background_target=request.background_target,
        checkpoint=checkpoint,
    )


def render_view(path, request: DisplayRequest, view: str, *, expected=None,
                checkpoint=None) -> tuple[dict, bytes]:
    """Render one region of a FITS source with the node preview's display curve.

    Statistics come from a strided sample of the full frame, so the curve can differ
    slightly from a widget preview that reduces before measuring. The request factor
    does not apply: regions keep their own size and the full view is capped by
    ``VIEW_EDGE``.
    """
    from astropy.io import fits
    from PIL import Image

    from ...assets import fits as frame_io
    from ...storage.manager import fingerprint, source_stat
    from . import stretch

    if view not in frame_io.VIEWS:
        raise StorageError("INVALID_REQUEST", "Unknown preview view")
    initial = fingerprint(source_stat(path))
    if expected is not None and list(initial) != list(expected):
        raise StorageError("SOURCE_CHANGED")
    planes = rows = None
    try:
        with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
            _, hdu = frame_io.image_hdu(hdus)
            header = hdu.header
            hdu.verify("exception")
            height, width = hdu.shape[-2:]
            top_down = str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
            bitpix = header["BITPIX"]
            divisor = (1 << bitpix) - 1 if bitpix > 0 else 1
            scale = frame_io.scaling_value(header, "BSCALE", 1) / divisor
            zero = frame_io.scaling_value(header, "BZERO", 0) / divisor
            blank = header.get("BLANK") if bitpix > 0 else None
            planes = hdu.data if len(hdu.shape) == 3 else hdu.data[None, ...]
            if request.auto_stretch:
                curves = stretch._statistics(planes, scale, zero, blank, request.linked,
                                             request.background_target).curves
            else:
                curves = (ChannelStretch(0.0, 1.0, 0.5),)
            region = frame_io.view_regions(width, height)[view]
            x, y, w, h = region
            start = y if top_down else height - y - h
            rows = planes[:, start:start + h, x:x + w]
            size = frame_io.preview_dimensions(width, height, VIEW_EDGE) if view == "full" else (w, h)
            images = [stretch._render_plane(rows[index], curves[min(index, len(curves) - 1)], size, top_down,
                                            scale, zero, blank, checkpoint) for index in range(len(rows))]
    except (fits.VerifyError, OSError, ValueError, TypeError, IndexError, KeyError, Warning) as exc:
        raise StorageError("FITS_INVALID") from exc
    finally:
        del planes, rows
    if fingerprint(source_stat(path)) != initial:
        raise StorageError("SOURCE_CHANGED")
    image = Image.merge("RGB", images) if len(images) == 3 else images[0]
    stream = BytesIO()
    image.save(stream, "PNG", compress_level=3)
    geometry = {"width": width, "height": height, "region": list(region), "channels": len(images),
                "rendered_size": list(size), "orientation": "TOP-DOWN" if top_down else "BOTTOM-UP",
                "display": request.mode}
    return geometry, stream.getvalue()


def render_pixels(pixels, header, display_range, request, checkpoint, *, curve=None, region=None, size=None):
    """Encode a linear frame, optionally sharing the baseline's exact stretch."""
    from PIL import Image

    from .stretch import _render_plane, _statistics

    planes = pixels if pixels.ndim == 3 else pixels[None, ...]
    top_down = str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
    height, width = planes.shape[-2:]
    low, high = display_range
    scale = 1 / (high - low)
    zero = -low * scale
    if curve is None:
        curve = (_statistics(planes, scale, zero, None, request.linked, request.background_target)
                 if request.auto_stretch else DisplayStretch(len(planes), (ChannelStretch(0, 1, 0.5),)))
    if curve.channels != len(planes):
        raise StorageError("FITS_INVALID", "Comparison preview channel counts differ")
    if region:
        x, y, w, h = region
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
            raise StorageError("INVALID_REQUEST", f"Preview region {region} exceeds {width}x{height}")
        start = y if top_down else height - y - h
        planes = planes[:, start:start + h, x:x + w]
    target = size or planes.shape[-2:][::-1]
    images = [_render_plane(p, curve.curves[min(i, len(curve.curves) - 1)], target, top_down,
                            scale, zero, None, checkpoint) for i, p in enumerate(planes)]
    image = Image.merge("RGB", images) if len(images) == 3 else images[0]
    stream = BytesIO()
    image.save(stream, "PNG", compress_level=3)
    return stream.getvalue(), curve
