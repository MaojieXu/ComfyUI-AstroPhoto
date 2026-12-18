from dataclasses import replace

import pytest
from tests_new.support.mcp import sample_operation

from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.mcp.discovery import Catalog


@pytest.mark.parametrize("name, category", [(" ", "a"), ("call_tool", "a"), ("get", "missing"), ("get", "b")])
def test_invalid_declarations_and_global_name_collisions(name, category):
    with pytest.raises(ValueError):
        Catalog({"a": "First", "b": "Second"}, [sample_operation("get", "a"), sample_operation(name, category)])


def test_visibility_and_permissions_are_evaluated_again_for_each_instance():
    rights = {"visible": True, "allowed": True}
    op = sample_operation("item")
    other = Catalog({"example": "Example"}, [op])
    catalog = Catalog(
        {"example": "Example", "empty": "Empty"}, [replace(op, visible=lambda: rights["visible"], allowed=lambda: rights["allowed"])]
    )
    assert catalog.available() == [{"name": "example", "description": "Example"}]
    first = catalog.describe("example")
    first["tools"][0]["outputSchema"].clear()
    assert "properties" in catalog.describe("example")["tools"][0]["outputSchema"]
    rights["allowed"] = False
    with pytest.raises(AstroPhotoError) as denied:
        catalog.call("item", {})
    assert denied.value.code is ErrorCode.UNAUTHORIZED_STORAGE_OPERATION
    rights["visible"] = False
    assert not catalog.available()
    with pytest.raises(AstroPhotoError) as hidden:
        catalog.call("item", {})
    assert hidden.value.code is ErrorCode.UNKNOWN_TOOL
    assert other.call("item", {})["value"] == "item"
