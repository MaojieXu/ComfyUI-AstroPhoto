from dataclasses import replace

import pytest
from tests.support.mcp import sample_operation

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.mcp.discovery import Catalog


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
    first = catalog.describe("example", ["item"], include_output=True)
    first["tools"][0]["outputSchema"].clear()
    assert "properties" in catalog.describe("example", ["item"], include_output=True)["tools"][0]["outputSchema"]
    rights["allowed"] = False
    with pytest.raises(AstroPhotoError) as denied:
        catalog.call("item", {})
    assert denied.value.code is ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION
    rights["visible"] = False
    assert not catalog.available()
    with pytest.raises(AstroPhotoError) as hidden:
        catalog.call("item", {})
    assert hidden.value.code is ApplicationErrorCode.UNKNOWN_TOOL
    assert other.call("item", {})["value"] == "item"


def test_schema_generation_is_lazy_and_atomic(monkeypatch):
    op = sample_operation("item")
    calls = []

    def schema(**kwargs):
        calls.append(kwargs.get("mode", "validation"))
        return {"type": "object"}

    monkeypatch.setattr(op.parameters, "model_json_schema", schema)
    monkeypatch.setattr(op.output, "model_json_schema", schema)
    catalog = Catalog({"example": "Example"}, [op, sample_operation("other")])
    catalog.describe("example")
    with pytest.raises(AstroPhotoError):
        catalog.describe("example", ["item", "unknown"], include_output=True)
    assert not calls
    catalog.describe("example", ["item"])
    assert calls == ["validation"]
    catalog.describe("example", ["other"], include_output=True)
    assert calls == ["validation", "validation", "serialization"]
