"""Validate original-pixel selections and map them to the delivered FITS grid."""

from json import loads
from math import isfinite
from typing import Literal, overload

from ....node_sdk import Geometry, Points, Rect, Region, Regions

Selection = Rect | Points | Regions


def _coordinates(value: object, length: int) -> tuple[int, ...]:
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"Expected {length} pixel coordinates")
    coordinates: list[int] = []
    for coordinate in value:
        if not isinstance(coordinate, int) or isinstance(coordinate, bool) or coordinate < 0:
            raise ValueError("Pixel coordinates must be non-negative integers")
        coordinates.append(coordinate)
    return tuple(coordinates)


def _region(value: object) -> Region:
    if not isinstance(value, dict):
        raise ValueError("Expected a region object")
    if not {"x", "y", "width", "height"} <= value.keys() or not value.keys() <= {
        "x",
        "y",
        "width",
        "height",
        "enabled",
        "override",
    }:
        raise ValueError("Expected region geometry fields")
    x, y, width, height = _coordinates([value["x"], value["y"], value["width"], value["height"]], 4)
    if not width or not height:
        raise ValueError("Rectangle dimensions must be positive")
    enabled = value.get("enabled", True)
    if type(enabled) is not bool:
        raise ValueError("Region enabled must be a boolean")
    override = value.get("override")
    parsed_override: dict[str, str | float] | None = None
    if override is not None:
        if not isinstance(override, dict):
            raise ValueError("Region override must be an object")
        parsed_override = {}
        for key, option in override.items():
            if not isinstance(key, str):
                raise ValueError("Region override keys must be strings")
            if isinstance(option, str):
                pass
            elif isinstance(option, (int, float)) and not isinstance(option, bool):
                if isinstance(option, float) and not isfinite(option):
                    raise ValueError("Region override values must be finite")
            else:
                raise ValueError("Region override values must be strings or numbers")
            parsed_override[key] = option
    return Region(x, y, width, height, enabled, parsed_override)


@overload
def parse_selection(kind: Literal["rect"], value: object) -> Rect | None: ...


@overload
def parse_selection(kind: Literal["points"], value: object) -> Points | None: ...


@overload
def parse_selection(kind: Literal["regions"], value: object) -> Regions | None: ...


def parse_selection(kind: Literal["rect", "points", "regions"], value: object) -> Selection | None:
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
        raise ValueError(f"Expected an array of {kind}")
    if kind == "points":
        points = []
        for point in decoded:
            x, y = _coordinates(point, 2)
            points.append((x, y))
        return tuple(points)
    return tuple(_region(region) for region in decoded)


def map_rect(rect: Rect, geometry: Geometry) -> Rect:
    return geometry.map_rect(rect)


def map_regions(regions: Regions, geometry: Geometry) -> Regions:
    mapped: list[Region] = []
    for region in regions:
        x, y, width, height = map_rect((region.x, region.y, region.width, region.height), geometry)
        mapped.append(Region(x, y, width, height, region.enabled, region.override))
    return tuple(mapped)


def map_points(points: Points, geometry: Geometry) -> Points:
    width, height = geometry.original_size
    current_width, current_height = geometry.current_size
    if any(x >= width or y >= height for x, y in points):
        raise ValueError("Point outside the original image")
    return tuple(((2 * x + 1) * current_width // (2 * width), (2 * y + 1) * current_height // (2 * height)) for x, y in points)
