"""Parse selections in the input FITS pixel grid."""

from json import loads
from math import isfinite
from typing import Literal, overload

from ....nodes import RectangleGeometryValue, SampleRegionRecord, SamplingPointValues, SamplingRegionValues

type PixelSelectionAlias = RectangleGeometryValue | SamplingPointValues | SamplingRegionValues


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
    validated_coordinate_values: list[int] = []
    for validated_coordinate_value in raw_coordinate_values:
        if (
            not isinstance(validated_coordinate_value, int)
            or isinstance(validated_coordinate_value, bool)
            or validated_coordinate_value < 0
        ):
            raise ValueError("Pixel coordinates must be non-negative integers")
        validated_coordinate_values.append(validated_coordinate_value)
    return tuple(validated_coordinate_values)


def _parse_region_record(raw_region_value: object) -> SampleRegionRecord:
    """Validate one serialized region record and construct its geometry value.

    Args:
        raw_region_value: JSON-decoded region object.

    Returns:
        Validated region with optional per-region overrides.
    """
    if not isinstance(raw_region_value, dict):
        raise ValueError("Expected a region object")
    if not {"x", "y", "width", "height"} <= raw_region_value.keys() or not raw_region_value.keys() <= {
        "x",
        "y",
        "width",
        "height",
        "enabled",
        "override",
    }:
        raise ValueError("Expected region geometry fields")
    region_left_pixels, region_top_pixels, region_width_pixels, region_height_pixels = _validate_pixel_coordinates(
        [
            raw_region_value["x"],
            raw_region_value["y"],
            raw_region_value["width"],
            raw_region_value["height"],
        ],
        4,
    )
    if not region_width_pixels or not region_height_pixels:
        raise ValueError("Rectangle dimensions must be positive")
    is_region_enabled = raw_region_value.get("enabled", True)
    if type(is_region_enabled) is not bool:
        raise ValueError("Region enabled must be a boolean")
    region_override_values = raw_region_value.get("override")
    validated_override_values: dict[str, str | float] | None = None
    if region_override_values is not None:
        if not isinstance(region_override_values, dict):
            raise ValueError("Region override must be an object")
        validated_override_values = {}
        for override_field_name, override_field_value in region_override_values.items():
            if not isinstance(override_field_name, str):
                raise ValueError("Region override keys must be strings")
            if isinstance(override_field_value, str):
                pass
            elif isinstance(override_field_value, (int, float)) and not isinstance(override_field_value, bool):
                if isinstance(override_field_value, float) and not isfinite(override_field_value):
                    raise ValueError("Region override values must be finite")
            else:
                raise ValueError("Region override values must be strings or numbers")
            validated_override_values[override_field_name] = override_field_value
    return SampleRegionRecord(
        region_left_pixels,
        region_top_pixels,
        region_width_pixels,
        region_height_pixels,
        is_region_enabled,
        validated_override_values,
    )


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
        rectangle_left_pixels, rectangle_top_pixels, rectangle_width_pixels, rectangle_height_pixels = _validate_pixel_coordinates(
            decoded_geometry_payload, 4
        )
        if not rectangle_width_pixels or not rectangle_height_pixels:
            raise ValueError("Rectangle dimensions must be positive")
        return rectangle_left_pixels, rectangle_top_pixels, rectangle_width_pixels, rectangle_height_pixels
    if not isinstance(decoded_geometry_payload, list):
        raise ValueError(f"Expected an array of {selection_geometry_kind}")
    if selection_geometry_kind == "points":
        parsed_point_values = []
        for coordinate_pair_values in decoded_geometry_payload:
            horizontal_coordinate_value, vertical_coordinate_value = _validate_pixel_coordinates(coordinate_pair_values, 2)
            parsed_point_values.append((horizontal_coordinate_value, vertical_coordinate_value))
        return tuple(parsed_point_values)
    return tuple(_parse_region_record(serialized_region_record) for serialized_region_record in decoded_geometry_payload)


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
