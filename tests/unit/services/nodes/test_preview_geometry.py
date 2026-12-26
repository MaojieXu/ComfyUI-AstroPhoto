"""Check the JSON selection boundary before an image operation consumes it."""

import pytest

from astrophoto.nodes import SampleRegionRecord
from astrophoto.services.nodes.preview.geometry import parse_geometry_selection


@pytest.mark.parametrize("cleared_selection_value", [None, "", "null"])
def test_cleared_selections_differ_from_empty_collections(cleared_selection_value):
    """An empty point or region array is an explicit selection."""
    for selection_geometry_kind in ("rect", "points", "regions"):
        assert parse_geometry_selection(selection_geometry_kind, cleared_selection_value) is None
    assert parse_geometry_selection("points", "[]") == ()
    assert parse_geometry_selection("regions", "[]") == ()


@pytest.mark.parametrize(
    ("selection_geometry_kind", "selection_json_text", "expected_error_text"),
    [
        ("rect", "[0,0,1]", "Expected 4 pixel coordinates"),
        ("rect", "[false,0,1,1]", "non-negative integers"),
        ("rect", "[0,0,0,2]", "dimensions must be positive"),
        ("points", "[[1,0],[-1,2]]", "non-negative integers"),
        ("points", "[[0,1.0]]", "non-negative integers"),
        ("regions", '[{"x":0,"y":0,"width":1}]', "Expected region geometry fields"),
        ("regions", '[{"x":0,"y":0,"width":1,"height":1,"extra":0}]', "Expected region geometry fields"),
        ("regions", '[{"x":0,"y":0,"width":1,"height":0}]', "dimensions must be positive"),
        ("regions", '[{"x":0,"y":0,"width":1,"height":1,"enabled":1}]', "enabled must be a boolean"),
        ("regions", '[{"x":0,"y":0,"width":1,"height":1,"override":[]}]', "override must be an object"),
        ("regions", '[{"x":0,"y":0,"width":1,"height":1,"override":{"a":true}}]', "strings or numbers"),
        ("regions", '[{"x":0,"y":0,"width":1,"height":1,"override":{"a":1e999}}]', "must be finite"),
    ],
)
def test_selection_rejects_invalid_geometry_and_overrides(selection_geometry_kind, selection_json_text, expected_error_text):
    """Retain the validation error for each malformed selection."""
    with pytest.raises(ValueError, match=expected_error_text):
        parse_geometry_selection(selection_geometry_kind, selection_json_text)


def test_region_overrides_keep_unmodified_json_scalars_and_do_not_leak_between_calls():
    """Each execution receives a fresh override mapping with original values."""
    region_selection_json = '[{"x":0,"y":1,"width":2,"height":3,"override":{"mode":"star","count":0,"sigma":1.5}}]'
    first_region_selection = parse_geometry_selection("regions", region_selection_json)
    assert first_region_selection is not None
    first_parameter_overrides = first_region_selection[0].parameter_override_map
    assert first_parameter_overrides is not None
    assert type(first_parameter_overrides["count"]) is int
    first_parameter_overrides.clear()
    assert parse_geometry_selection("regions", region_selection_json) == (
        SampleRegionRecord(0, 1, 2, 3, parameter_override_map={"mode": "star", "count": 0, "sigma": 1.5}),
    )
