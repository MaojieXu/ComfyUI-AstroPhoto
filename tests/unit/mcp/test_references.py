"""Unit contracts for short MCP wire reference encoding and decoding."""

import pytest

from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.mcp.references import WireReferenceRegistry, mcp_session_scope


def test_reference_collision_preserves_both_purposes(monkeypatch):
    simulated_random_offsets = iter((0, 0, 99_999_998))
    monkeypatch.setattr("astrophoto.mcp.references.randbelow", lambda _: next(simulated_random_offsets))
    wire_reference_registry = WireReferenceRegistry()
    original_reference_values = {"preview_id": "same", "confirmation": "same"}
    encoded_wire_payload = wire_reference_registry.encode_output_references(original_reference_values.copy(), "db")
    assert encoded_wire_payload == {"preview_id": 1, "confirmation": 99_999_999}
    assert wire_reference_registry.decode_input_references(encoded_wire_payload, "db") == original_reference_values
    assert wire_reference_registry.encode_output_references(original_reference_values.copy(), "db") == encoded_wire_payload


def test_recent_lookup_preserves_the_active_preview(monkeypatch):
    monkeypatch.setattr("astrophoto.mcp.references.MAX_MCP_REFERENCES", 2)
    wire_reference_registry = WireReferenceRegistry()
    active_preview_reference = wire_reference_registry.encode_output_references(
        {"preview_id": "first"},
        "db",
    )
    idle_preview_reference = wire_reference_registry.encode_output_references(
        {"preview_id": "second"},
        "db",
    )
    assert wire_reference_registry.decode_input_references(active_preview_reference, "db") == {"preview_id": "first"}
    wire_reference_registry.encode_output_references({"next_cursor": "next"}, "db")
    assert wire_reference_registry.decode_input_references(active_preview_reference, "db") == {"preview_id": "first"}
    with pytest.raises(AstroPhotoError):
        wire_reference_registry.decode_input_references(idle_preview_reference, "db")
    assert wire_reference_registry.encode_output_references({"preview_id": "first"}, "db") == (active_preview_reference)
    assert wire_reference_registry.decode_input_references({"after": None}, "db") == {"after": None}


def test_references_keep_scope_and_original_values(monkeypatch):
    monkeypatch.setattr("astrophoto.mcp.references.MAX_MCP_REFERENCES", 4)
    wire_reference_registry = WireReferenceRegistry()
    original_wire_payload: dict[str, object] = {
        "preview_id": "a" * 32,
        "destination": "b" * 32,
        "confirmation": "signed",
        "next_cursor": "cursor",
    }
    encoded_wire_payload = wire_reference_registry.encode_output_references(
        original_wire_payload.copy(),
        "db",
    )
    assert all(
        type(encoded_reference_value) is int and 0 < encoded_reference_value < 100_000_000
        for encoded_reference_value in encoded_wire_payload.values()
    )
    assert (
        wire_reference_registry.encode_output_references(
            original_wire_payload.copy(),
            "db",
        )
        == encoded_wire_payload
    )
    encoded_wire_payload["after"] = encoded_wire_payload.pop("next_cursor")
    original_wire_payload["after"] = original_wire_payload.pop("next_cursor")
    assert wire_reference_registry.decode_input_references(encoded_wire_payload, "db") == original_wire_payload
    with pytest.raises(AstroPhotoError):
        wire_reference_registry.decode_input_references(encoded_wire_payload, "other")
    session_scope_token = mcp_session_scope.set("other")
    try:
        with pytest.raises(AstroPhotoError):
            wire_reference_registry.decode_input_references(encoded_wire_payload, "db")
    finally:
        mcp_session_scope.reset(session_scope_token)
    for invalid_reference_value in (
        True,
        "signed",
        encoded_wire_payload["destination"],
        -1,
    ):
        with pytest.raises(AstroPhotoError):
            wire_reference_registry.decode_input_references(
                {"confirmation": invalid_reference_value},
                "db",
            )
    wire_reference_registry.encode_output_references({"destination": "fresh"}, "db")
    with pytest.raises(AstroPhotoError):
        wire_reference_registry.decode_input_references(
            {"preview_id": encoded_wire_payload["preview_id"]},
            "db",
        )
