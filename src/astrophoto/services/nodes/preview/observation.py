"""Render display-only views of already published FITS results."""

from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

import imagecodecs
import numpy as np
from numpy.typing import NDArray

from ....schemas.node_preview import ComparePreview, CropPreview, FullPreview, InspectPreview, PreviewImage
from ..results import Kind, NodeResult, NodeResults, ResultInfo
from .display import _TARGETS, _curves, _display_scale, _matrix_view, _overview, _planes
from .frames import ImageHDU, MatrixFrame, default_display_range, open_image
from .stretch import ChannelStretch, render_panel

type Size = tuple[int, int]
type Rect = tuple[int, int, int, int]


def fit(size: Size, edge: int) -> Size:
    factor = min(1, edge / max(size))
    return max(1, round(size[0] * factor)), max(1, round(size[1] * factor))


def crop(size: Size, center: list[float], extent: list[int]) -> Rect:
    width, height = min(size[0], extent[0]), min(size[1], extent[1])
    left = min(size[0] - width, max(0, round(size[0] * center[0] - width / 2)))
    top = min(size[1] - height, max(0, round(size[1] * center[1] - height / 2)))
    return left, top, width, height


@dataclass(frozen=True)
class Frame:
    ref: NodeResult
    kind: Kind
    info: ResultInfo
    hdu: ImageHDU

    @property
    def size(self) -> Size:
        return self.hdu.shape[-1], self.hdu.shape[-2]

    @property
    def top_down(self) -> bool:
        return isinstance(self.hdu, MatrixFrame) or str(self.hdu.header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"

    def bounds(self) -> tuple[float, float]:
        return self.info.display_range or default_display_range(self.hdu.header)


def observe(
    results: NodeResults,
    refs: list[NodeResult],
    request: FullPreview | ComparePreview,
) -> tuple[bytes, list[PreviewImage]]:
    with ExitStack() as stack:
        acquired: list[tuple[Path | MatrixFrame, Kind, ResultInfo]] = []
        with results.lock:
            for ref in refs:
                acquired.append(stack.enter_context(results.observe_image(ref)))
        frames = [
            Frame(ref, kind, info, stack.enter_context(open_image(path))) for ref, (path, kind, info) in zip(refs, acquired, strict=True)
        ]
        image, panels = _observe(frames, request)
    return encode_png(image), panels


def encode_png(image: NDArray[np.uint16] | NDArray[np.uint8]) -> bytes:
    return imagecodecs.png_encode(image, level=1, filter=imagecodecs.PNG.FILTER.NONE)


def _observe(
    frames: list[Frame], request: FullPreview | ComparePreview
) -> tuple[NDArray[np.uint16] | NDArray[np.uint8], list[PreviewImage]]:
    first = frames[0]
    target = _TARGETS.get(request.stretch)
    shared = request.stretch_scope == "shared"
    scale = request.scale if isinstance(request, (ComparePreview, CropPreview)) else None
    # Each region carries its origin in display-oriented cache coordinates.
    panels: list[tuple[Frame, Rect, Size, str, Size]] = []
    if isinstance(request, ComparePreview):
        second = frames[1]
        if scale == "matched":
            if first.size != second.size or first.info.placement != second.info.placement:
                raise ValueError("PREVIEW_GEOMETRY_MISMATCH")
            left = right = crop(first.size, request.center, request.size)
            size = fit(left[2:], request.max_edge)
            sizes = size, size
        else:
            left, right = (crop(frame.size, request.center, request.size) for frame in frames)
            sizes = left[2:], right[2:]
        panels = [(first, left, sizes[0], "before", (0, 0)), (second, right, sizes[1], "after", (sizes[0][0], 0))]
    elif isinstance(request, InspectPreview):
        points = [(x, y) for y in (0.0, 0.5, 1.0) for x in (0.0, 0.5, 1.0)]
        names = ["top_left", "top", "top_right", "left", "center", "right", "bottom_left", "bottom", "bottom_right"]
        indexes = (0, 2, 4, 6, 8) if request.layout == "corners_center" else range(9)
        for index, point in enumerate(indexes):
            rect = crop(first.size, list(points[point]), [request.tile_size] * 2)
            size = rect[2:]
            panels.append((first, rect, size, names[point], (index % 3 * size[0], index // 3 * size[1])))
        if request.layout == "corners_center":
            rect = (0, 0, *first.size)
            size = fit(first.size, request.tile_size)
            panels.append((first, rect, size, "overview", (2 * panels[0][2][0], panels[0][2][1])))
    elif isinstance(request, CropPreview):
        rect = crop(first.size, request.center, request.size)
        size = fit(rect[2:], request.max_edge) if scale == "matched" else rect[2:]
        panels = [(first, rect, size, "image", (0, 0))]
    else:
        panels = [(first, (0, 0, *first.size), fit(first.size, request.max_edge), "image", (0, 0))]

    curves: tuple[ChannelStretch, ...] | None = None
    if shared and target is not None:
        curves = _curves(first.hdu, _display_scale(first.hdu.header, first.bounds()), request.linked, target)
        if not request.linked and any(len(frame.hdu.shape) != len(first.hdu.shape) for frame in frames):
            raise ValueError("PREVIEW_CHANNEL_MISMATCH")
    rgb = any(len(frame.hdu.shape) == 3 for frame in frames)
    width = max(pos[0] + size[0] for _, _, size, _, pos in panels)
    height = max(pos[1] + size[1] for _, _, size, _, pos in panels)
    matrix = isinstance(first.hdu, MatrixFrame)
    image = np.zeros((height, width, 3) if rgb else (height, width), dtype=np.uint8 if matrix else np.uint16)
    metadata = []
    local_curves: dict[int, tuple[ChannelStretch, ...]] = {}
    for frame, rect, size, label, position in panels:
        x, y, w, h = rect
        row = y if frame.top_down else frame.size[1] - y - h
        planes = _planes(frame.hdu)[:, row : row + h, x : x + w]
        samples = _display_scale(frame.hdu.header, frame.bounds())
        if not curves and id(frame) not in local_curves:
            local_curves[id(frame)] = _curves(frame.hdu, samples, request.linked, target)
        computed = curves or local_curves[id(frame)]
        if matrix and isinstance(frame.hdu, MatrixFrame):
            area = None if (w, h) == frame.size else list(rect)
            panel = _matrix_view(frame.hdu, _planes(frame.hdu), computed, samples, area, 0)
            if size != (w, h):
                panel = _overview(panel, *size)
        else:
            panel = render_panel(planes, computed, frame.top_down, samples, size, byte_pixels=matrix)
        left, top = position
        image[top : top + size[1], left : left + size[0]] = panel[..., None] if rgb and panel.ndim == 2 else panel
        port, separator, frame_index = frame.ref.port.rpartition(".")
        metadata.append(
            PreviewImage(
                node_id=int(frame.ref.node_id),
                port=port if separator else frame.ref.port,
                frame=int(frame_index) if separator else 0,
                generation=frame.ref.generation,
                kind=frame.kind,
                original_size=frame.size,
                source_size=frame.size,
                region=rect,
                image_size=size,
                panel=label,
                position=position,
            )
        )
    return image, metadata
