import pytest

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.mcp.references import References, session_scope


def test_recent_lookup_preserves_the_active_preview(monkeypatch):
    monkeypatch.setattr("astrophoto.mcp.references.MAX_MCP_REFERENCES", 2)
    refs = References()
    active = refs.encode({"preview_id": "first"}, "db")
    idle = refs.encode({"preview_id": "second"}, "db")
    assert refs.decode(active, "db") == {"preview_id": "first"}
    refs.encode({"next_cursor": "next"}, "db")
    assert refs.decode(active, "db") == {"preview_id": "first"}
    with pytest.raises(AstroPhotoError):
        refs.decode(idle, "db")
    assert refs.encode({"preview_id": "first"}, "db") == active
    assert refs.decode({"after": None}, "db") == {"after": None}


def test_references_keep_scope_and_original_values(monkeypatch):
    monkeypatch.setattr("astrophoto.mcp.references.MAX_MCP_REFERENCES", 4)
    refs = References()
    raw: dict[str, object] = {"preview_id": "a" * 32, "destination": "b" * 32, "confirmation": "signed", "next_cursor": "cursor"}
    shown = refs.encode(raw.copy(), "db")
    assert all(type(value) is int and 0 < value < 100_000_000 for value in shown.values())
    assert refs.encode(raw.copy(), "db") == shown
    shown["after"] = shown.pop("next_cursor")
    raw["after"] = raw.pop("next_cursor")
    assert refs.decode(shown, "db") == raw
    with pytest.raises(AstroPhotoError):
        refs.decode(shown, "other")
    token = session_scope.set("other")
    try:
        with pytest.raises(AstroPhotoError):
            refs.decode(shown, "db")
    finally:
        session_scope.reset(token)
    for wrong in (True, "signed", shown["destination"], -1):
        with pytest.raises(AstroPhotoError):
            refs.decode({"confirmation": wrong}, "db")
    refs.encode({"destination": "fresh"}, "db")
    with pytest.raises(AstroPhotoError):
        refs.decode({"preview_id": shown["preview_id"]}, "db")
