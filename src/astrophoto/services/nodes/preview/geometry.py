"""Parse selections in the input FITS pixel grid."""

from json import loads
from math import isfinite
from typing import Literal, overload

from ....nodes import RectangleGeometryValue, SampleRegionRecord, SamplingPointValues, SamplingRegionValues

type PixelSelectionAlias = RectangleGeometryValue | SamplingPointValues | SamplingRegionValues

_REQUIRED_REGION_FIELDS = frozenset({"x", "y", "width", "height"})
_ALLOWED_REGION_FIELDS = _REQUIRED_REGION_FIELDS | {"enabled", "override"}


def _validate_pixel_coordinates(raw_coordinate_values: object, expected_coordinate_count: int) -> tuple[int, ...]:
    """Validate one array of non-negative integer pixel coordinates.

    Args:
        raw_coordinate_values: JSON-decoded coordinate list.
        expected_coordinate_count: Required number of coordinates.

    Returns:
        Validated coordinate values in original order.
    """
    if not isinstance(raw_coordinate_values, list) or len(raw_coordinate_values) != expected_coordinate_count:
        raise ValueError(f"Expected {expected_coordinate_count} pixel coordinates")
    for candidate_coordinate_value in raw_coordinate_values:
        if type(candidate_coordinate_value) is not int or candidate_coordinate_value < 0:
            raise ValueError("Pixel coordinates must be non-negative integers")
    return tuple(raw_coordinate_values)


def _parse_rectangle_bounds(decoded_rectangle_values: object) -> RectangleGeometryValue:
    """Validate the shared crop and sampling rectangle format before image bounds are known.

    Args:
        decoded_rectangle_values: Left, top, width and height from a decoded JSON selection.
    """
    left_offset_pixels, top_offset_pixels, rectangle_width_pixels, rectangle_height_pixels = _validate_pixel_coordinates(
        decoded_rectangle_values, 4
    )
    if not rectangle_width_pixels or not rectangle_height_pixels:
        raise ValueError("Rectangle dimensions must be positive")
    return left_offset_pixels, top_offset_pixels, rectangle_width_pixels, rectangle_height_pixels


def _parse_region_record(decoded_region_value: object) -> SampleRegionRecord:
    """Validate one serialized region record and construct its geometry value.

    Args:
        decoded_region_value: One member of the freshly decoded JSON region array.

    Returns:
        Validated region with optional per-region overrides.
    """
    if not isinstance(decoded_region_value, dict):
        raise ValueError("Expected a region object")
    if not _REQUIRED_REGION_FIELDS <= decoded_region_value.keys() <= _ALLOWED_REGION_FIELDS:
        raise ValueError("Expected region geometry fields")
    region_pixel_bounds = _parse_rectangle_bounds(
        [decoded_region_value["x"], decoded_region_value["y"], decoded_region_value["width"], decoded_region_value["height"]]
    )
    is_region_enabled = decoded_region_value.get("enabled", True)
    if type(is_region_enabled) is not bool:
        raise ValueError("Region enabled must be a boolean")
    region_override_values = decoded_region_value.get("override")
    if region_override_values is not None:
        if not isinstance(region_override_values, dict):
            raise ValueError("Region override must be an object")
        # Each json.loads call creates a fresh mapping with string keys.
        for override_field_value in region_override_values.values():
            if type(override_field_value) not in (str, int, float):
                raise ValueError("Region override values must be strings or numbers")
            if isinstance(override_field_value, float) and not isfinite(override_field_value):
                raise ValueError("Region override values must be finite")
    return SampleRegionRecord(*region_pixel_bounds, is_region_enabled, region_override_values)


@overload
def parse_geometry_selection(selection_geometry_kind: Literal["rect"], raw_selection_payload: object) -> RectangleGeometryValue | None:
    """Parse a rectangle selection payload."""
    ...


@overload
def parse_geometry_selection(selection_geometry_kind: Literal["points"], raw_selection_payload: object) -> SamplingPointValues | None:
    """Parse a sample-point selection payload."""
    ...


@overload
def parse_geometry_selection(selection_geometry_kind: Literal["regions"], raw_selection_payload: object) -> SamplingRegionValues | None:
    """Parse a multi-region selection payload."""
    ...


def parse_geometry_selection(
    selection_geometry_kind: Literal["rect", "points", "regions"], raw_selection_payload: object
) -> PixelSelectionAlias | None:
    """Parse one geometry parameter payload into the declared selection shape.

    Args:
        selection_geometry_kind: Declared rectangle, point, or region geometry kind.
        raw_selection_payload: Untrusted JSON string or already cleared empty value.

    Returns:
        Parsed selection or None when no geometry was supplied.
    """
    if raw_selection_payload is None or raw_selection_payload == "":
        return None
    if not isinstance(raw_selection_payload, str):
        raise ValueError("Expected a JSON geometry string")
    decoded_geometry_payload: object = loads(raw_selection_payload)
    if decoded_geometry_payload is None:
        return None
    if selection_geometry_kind == "rect":
        return _parse_rectangle_bounds(decoded_geometry_payload)
    if not isinstance(decoded_geometry_payload, list):
        raise ValueError(f"Expected an array of {selection_geometry_kind}")
    if selection_geometry_kind == "points":
        parsed_point_values = []
        for coordinate_pair_values in decoded_geometry_payload:
            horizontal_coordinate_value, vertical_coordinate_value = _validate_pixel_coordinates(coordinate_pair_values, 2)
            parsed_point_values.append((horizontal_coordinate_value, vertical_coordinate_value))
        return tuple(parsed_point_values)
    return tuple(_parse_region_record(decoded_region_value) for decoded_region_value in decoded_geometry_payload)


def validate_rectangle_bounds(candidate_rectangle_bounds: RectangleGeometryValue, image_pixel_dimensions: tuple[int, int]) -> None:
    """Reject a rectangle that extends outside the original image grid.

    Args:
        candidate_rectangle_bounds: Left, top, width, and height in image pixels.
        image_pixel_dimensions: Original image width and height in pixels.
    """
    rectangle_left_pixels, rectangle_top_pixels, rectangle_width_pixels, rectangle_height_pixels = candidate_rectangle_bounds
    if (
        rectangle_left_pixels + rectangle_width_pixels > image_pixel_dimensions[0]
        or rectangle_top_pixels + rectangle_height_pixels > image_pixel_dimensions[1]
    ):
        raise ValueError("Rectangle outside the original image")
