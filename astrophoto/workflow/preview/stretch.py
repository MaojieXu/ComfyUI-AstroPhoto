"""Generate comparable, read-only display previews from mono and RGB FITS images."""

from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from ...assets import fits as frame_io
from ...core.errors import FailureEvidence, StorageError
from ...storage.manager import fingerprint, source_stat


@dataclass(frozen=True)
class ChannelStretch:
    black: float
    white: float
    midtone: float


@dataclass(frozen=True)
class DisplayStretch:
    channels: int
    curves: tuple[ChannelStretch, ...]


def _physical(pixels, scale, zero, blank):
    import numpy as np

    values = pixels.astype(np.float64)
    with np.errstate(invalid="ignore", over="ignore"):
        values *= scale
        values += zero
    if blank is not None:
        values[pixels == blank] = np.nan
    return values


def _curve(values, target):
    import numpy as np

    finite = values[np.isfinite(values)]
    if not finite.size:
        raise StorageError("FITS_INVALID", "No finite FITS samples for display stretch",
                           diagnostic=FailureEvidence("calculate_display_stretch", "fits_no_finite_samples"))
    if finite.min() == finite.max():
        # A constant sample provides no contrast estimate. Preserve its nominal linear brightness.
        return ChannelStretch(0.0, 1.0, 0.5)
    median, highlight = np.quantile(finite, (0.5, 0.999))
    deviation = np.median(np.abs(finite - median))
    # Keep nominal full scale available for brighter pixels produced by processing.
    white = max(1.0, highlight, median + deviation)
    # A quantized background can have zero MAD despite non-uniform samples. Use one display code.
    black = median - (2.8 * deviation if deviation else 1 / 255)
    background = np.clip((median - black) / (white - black), 0.0, 1.0)
    midtone = background * (1 - target) / (target + background * (1 - 2 * target))
    epsilon = np.finfo(np.float64).eps
    return ChannelStretch(float(black), float(white), float(np.clip(midtone, epsilon, 1 - epsilon)))


def _sample_step(extent):
    """Keep at least 128 samples per axis (at most ~383), odd so a 2x2 CFA contributes every phase."""
    return max(1, round(extent / 256)) | 1


def _statistics(planes, scale, zero, blank, linked, target):
    height, width = planes.shape[-2:]
    sample = _physical(planes[:, ::_sample_step(height), ::_sample_step(width)], scale, zero, blank)
    del planes
    curves = (_curve(sample, target),) if linked else tuple(_curve(plane, target) for plane in sample)
    return DisplayStretch(len(sample), curves)


def _render_plane(plane, curve, size, top_down, scale, zero, blank, checkpoint):
    import numpy as np
    from PIL import Image

    height, width = plane.shape
    display = np.empty((height, width), dtype=np.uint8)
    for start in range(0, height, 64):
        if checkpoint is not None:
            try:
                checkpoint()
            except Exception:
                # A cancellation traceback retained by the caller must not lock the FITS on Windows.
                del plane
                raise
        end = min(height, start + 64)
        values = _physical(plane[start:end], scale, zero, blank)
        values[~np.isfinite(values)] = curve.black
        with np.errstate(over="ignore"):
            values -= curve.black
            values /= curve.white - curve.black
        np.clip(values, 0, 1, out=values)
        midtone = curve.midtone
        values = (255 * (1 - midtone)) * values / (midtone + (1 - 2 * midtone) * values)
        np.rint(values, out=values)
        if top_down:
            display[start:end] = values
        else:
            display[height - end:height - start] = values[::-1]
    image = Image.fromarray(display)
    return image if image.size == size else image.resize(size, Image.Resampling.BILINEAR)


def resize_linear_plane(plane, size, scale, zero, blank):
    """Resize finite linear samples and leave pixels without data blank."""
    import numpy as np
    from PIL import Image

    values = _physical(plane, scale, zero, blank).astype(np.float32)
    valid = np.isfinite(values)
    values[~valid] = 0
    resized = np.array(Image.fromarray(values).resize(size, Image.Resampling.BILINEAR))
    if valid.all():
        return resized
    weights = np.asarray(Image.fromarray(valid.astype(np.float32)).resize(size, Image.Resampling.BILINEAR))
    np.divide(resized, weights, out=resized, where=weights > 0)
    resized[weights <= 0] = np.nan
    return resized


def render_preview_png(
    path: Path,
    *,
    resize_factor: int = 1,
    longest_edge: int | None = None,
    linked: bool = True,
    auto_stretch: bool = True,
    background_target: float = 0.25,
    resize_before_stretch: bool = False,
    stretch: DisplayStretch | None = None,
    checkpoint: Callable[[], None] | None = None,
) -> tuple[bytes, DisplayStretch]:
    """Compute display parameters for the before image and reuse them for the after image."""
    try:
        from astropy.io import fits
        from PIL import Image
    except ImportError as exc:
        raise StorageError("FITS_DEPENDENCY_UNAVAILABLE",
                           diagnostic=FailureEvidence("load_preview_dependencies", "fits_dependency_unavailable")) from exc

    if resize_factor not in (1, 2, 4, 8, 16):
        raise ValueError("Invalid preview resize factor")
    if path.suffix.lower() not in frame_io.SUFFIXES:
        raise StorageError("FITS_INVALID",
                           diagnostic=FailureEvidence("validate_preview_source", "fits_extension_unsupported"))
    initial = fingerprint(source_stat(path))
    if checkpoint is not None:
        checkpoint()
    try:
        with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
            _, hdu = frame_io.image_hdu(hdus)
            hdu.verify("exception")
            header = hdu.header
            height, width = hdu.shape[-2:]
            size = (frame_io.preview_dimensions(width, height, longest_edge) if longest_edge is not None
                    else frame_io.preview_dimensions(width, height, 0, resize_factor=resize_factor))
            top_down = str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"
            bitpix = header["BITPIX"]
            divisor = (1 << bitpix) - 1 if bitpix > 0 else 1
            scale = frame_io.scaling_value(header, "BSCALE", 1) / divisor
            zero = frame_io.scaling_value(header, "BZERO", 0) / divisor
            blank = header.get("BLANK") if bitpix > 0 else None
            planes = hdu.data if len(hdu.shape) == 3 else hdu.data[None, ...]
            images = []
            try:
                if resize_before_stretch and size != (width, height):
                    import numpy as np

                    reduced = []
                    for plane in planes:
                        if checkpoint is not None:
                            checkpoint()
                        reduced.append(resize_linear_plane(plane, size, scale, zero, blank))
                    del plane
                    planes = np.stack(reduced)
                    scale, zero, blank = 1, 0, None
                if stretch is None:
                    stretch = (_statistics(planes, scale, zero, blank, linked, background_target) if auto_stretch else
                               DisplayStretch(len(planes), (ChannelStretch(0.0, 1.0, 0.5),)))
                if stretch.channels != len(planes):
                    raise StorageError("FITS_INVALID", "Preview image channel count changed",
                                       diagnostic=FailureEvidence("render_preview", "fits_channel_count_changed"))
                for index in range(len(planes)):
                    curve = stretch.curves[min(index, len(stretch.curves) - 1)]
                    images.append(_render_plane(planes[index], curve, size, top_down, scale, zero, blank, checkpoint))
            finally:
                del planes
    except (fits.VerifyError, OSError, ValueError, TypeError, IndexError, KeyError, Warning) as exc:
        raise StorageError("FITS_INVALID",
                           diagnostic=FailureEvidence("decode_fits", "fits_decode_failed")) from exc
    if fingerprint(source_stat(path)) != initial:
        raise StorageError("SOURCE_CHANGED",
                           diagnostic=FailureEvidence("render_preview", "source_changed"))
    if checkpoint is not None:
        checkpoint()
    image = Image.merge("RGB", images) if len(images) == 3 else images[0]
    stream = BytesIO()
    image.save(stream, "PNG", compress_level=3)
    if checkpoint is not None:
        checkpoint()
    return stream.getvalue(), stretch
