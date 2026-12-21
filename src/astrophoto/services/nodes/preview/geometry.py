"""Validate original-pixel selections and map them to the delivered FITS grid."""

from json import loads
from typing import Literal, overload

from ....node_sdk import Geometry, Points, Rect

Selection = Rect | Points


def _coordinates(value: object, length: int) -> tuple[int, ...]:
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"Expected {length} pixel coordinates")
    coordinates: list[int] = []
    for coordinate in value:
        if not isinstance(coordinate, int) or isinstance(coordinate, bool) or coordinate < 0:
            raise ValueError("Pixel coordinates must be non-negative integers")
        coordinates.append(coordinate)
    return tuple(coordinates)


@overload
def parse_selection(kind: Literal["rect"], value: object) -> Rect | None: ...


@overload
def parse_selection(kind: Literal["points"], value: object) -> Points | None: ...


def parse_selection(kind: Literal["rect", "points"], value: object) -> Selection | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError("Expected a JSON geometry string")
    decoded: object = loads(value)
    if decoded is None:
        return None
    if kind == "rect":
        x, y, width, height = _coordinates(decoded, 4)
        if not width or not height:
            raise ValueError("Rectangle dimensions must be positive")
        return x, y, width, height
    if not isinstance(decoded, list):
        raise ValueError("Expected an array of points")
    points = []
    for point in decoded:
        x, y = _coordinates(point, 2)
        points.append((x, y))
    return tuple(points)


def map_rect(rect: Rect, geometry: Geometry) -> Rect:
    x, y, width, height = rect
    full_width, full_height = geometry.original_size
    current_width, current_height = geometry.current_size
    if x + width > full_width or y + height > full_height:
        raise ValueError("Rectangle outside the original image")
    left = x * current_width // full_width
    top = y * current_height // full_height
    right = ((x + width) * current_width + full_width - 1) // full_width
    bottom = ((y + height) * current_height + full_height - 1) // full_height
    return left, top, right - left, bottom - top


def map_points(points: Points, geometry: Geometry) -> Points:
    width, height = geometry.original_size
    current_width, current_height = geometry.current_size
    if any(x >= width or y >= height for x, y in points):
        raise ValueError("Point outside the original image")
    return tuple(((2 * x + 1) * current_width // (2 * width), (2 * y + 1) * current_height // (2 * height)) for x, y in points)
