"""Render display-only views of already published FITS results."""

from contextlib import ExitStack
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image

from ....node_sdk import Geometry
from ....schemas.node_preview import ComparePreview, CropPreview, FullPreview, InspectPreview, PreviewImage
from ..results import Kind, NodeResult, NodeResults, ResultInfo
from .display import _TARGETS, _display_scale, _planes
from .frames import ImageHDU, default_display_range, open_image
from .geometry import map_rect
from .stretch import LINEAR, ChannelStretch, render_plane, statistics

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
    def original(self) -> Size:
        return self.info.original_size or self.size

    @property
    def top_down(self) -> bool:
        return str(self.hdu.header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"

    def bounds(self) -> tuple[float, float]:
        return self.info.display_range or default_display_range(self.hdu.header)

    def map(self, rect: Rect) -> Rect:
        return map_rect(rect, Geometry(self.original, self.size))


def observe(
    results: NodeResults,
    refs: list[NodeResult],
    request: FullPreview | ComparePreview,
) -> tuple[bytes, list[PreviewImage]]:
    with ExitStack() as stack:
        acquired: list[tuple[Path, Kind, ResultInfo]] = []
        with results.lock:
            for ref in refs:
                acquired.append(stack.enter_context(results.acquire_with_info(ref, formal=False)))
        frames = [
            Frame(ref, kind, info, stack.enter_context(open_image(path))) for ref, (path, kind, info) in zip(refs, acquired, strict=True)
        ]
        image, panels = _observe(frames, request)
    with BytesIO() as output:
        image.save(output, "PNG", compress_level=3)
        return output.getvalue(), panels


def _observe(frames: list[Frame], request: FullPreview | ComparePreview) -> tuple[Image.Image, list[PreviewImage]]:
    first = frames[0]
    target = _TARGETS.get(request.stretch)
    shared = request.stretch_scope == "shared"
    scale = request.scale if isinstance(request, (ComparePreview, CropPreview)) else None
    # Each region carries its origin in display-oriented cache coordinates.
    panels: list[tuple[Frame, Rect, Size, str, Size]] = []
    if isinstance(request, ComparePreview):
        second = frames[1]
        if scale == "matched":
            if first.original != second.original or first.info.placement != second.info.placement:
                raise ValueError("PREVIEW_GEOMETRY_MISMATCH")
            selection = crop(first.original, request.center, request.size)
            left, right = first.map(selection), second.map(selection)
            size = fit((min(left[2], right[2]), min(left[3], right[3])), request.max_edge)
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
        rect = (
            first.map(crop(first.original, request.center, request.size))
            if scale == "matched"
            else crop(first.size, request.center, request.size)
        )
        size = fit(rect[2:], request.max_edge) if scale == "matched" else rect[2:]
        panels = [(first, rect, size, "image", (0, 0))]
    else:
        panels = [(first, (0, 0, *first.size), fit(first.size, request.max_edge), "image", (0, 0))]

    curves: tuple[ChannelStretch, ...] | None = None
    if shared and target is not None:
        curves = statistics(_planes(first.hdu), _display_scale(first.hdu.header, first.bounds()), request.linked, target)
        if not request.linked and any(len(frame.hdu.shape) != len(first.hdu.shape) for frame in frames):
            raise ValueError("PREVIEW_CHANNEL_MISMATCH")
    color = "RGB" if any(len(frame.hdu.shape) == 3 for frame in frames) else "L"
    image = Image.new(
        color, (max(pos[0] + size[0] for _, _, size, _, pos in panels), max(pos[1] + size[1] for _, _, size, _, pos in panels))
    )
    metadata = []
    for frame, rect, size, label, position in panels:
        x, y, w, h = rect
        row = y if frame.top_down else frame.size[1] - y - h
        planes = _planes(frame.hdu)[:, row : row + h, x : x + w]
        samples = _display_scale(frame.hdu.header, frame.bounds())
        computed = curves or ((LINEAR,) if target is None else statistics(planes, samples, request.linked, target))
        rendered = [
            render_plane(plane, computed[min(index, len(computed) - 1)], frame.top_down, samples, float32=True)
            for index, plane in enumerate(planes)
        ]
        if rendered[0].size != size:
            rendered = [channel.resize(size, Image.Resampling.BILINEAR) for channel in rendered]
        panel = Image.merge("RGB", rendered) if len(rendered) == 3 else rendered[0]
        image.paste(panel, position)
        port, separator, frame_index = frame.ref.port.rpartition(".")
        metadata.append(
            PreviewImage(
                node_id=int(frame.ref.node_id),
                port=port if separator else frame.ref.port,
                frame=int(frame_index) if separator else 0,
                generation=frame.ref.generation,
                kind=frame.kind,
                original_size=frame.original,
                source_size=frame.size,
                region=rect,
                image_size=size,
                panel=label,
                position=position,
            )
        )
    return image, metadata
