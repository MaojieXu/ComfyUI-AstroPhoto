from types import SimpleNamespace

from astrophoto.host import compatibility
from astrophoto.system.status import status_payload


def _runtime():
    return SimpleNamespace(node_registered=lambda: False, routes_registered=False, trusted_local=False,
                           processing_bundle=None, config=SimpleNamespace(extension_id="test", version="1"),
                           lifecycle=SimpleNamespace(view=lambda: ({"status": "not_open", "data_root": {"path": "x"},
                                                                    "storage_instance_id": None, "error": None}, None)))


def test_supported_unknown_and_unsupported_versions_are_distinct(monkeypatch):
    monkeypatch.setattr(compatibility, "_backend_version", lambda: "0.46.0")
    monkeypatch.setattr(compatibility, "_frontend_version", lambda: "1.59.6")
    result = compatibility.payload(_runtime())
    assert result["state"] == "supported"
    assert [item["component"] for item in result["components"]] == ["backend", "frontend"]
    assert [item["state"] for item in result["components"]] == ["supported", "supported"]

    monkeypatch.setattr(compatibility, "_backend_version", lambda: "0.47.0")
    result = compatibility.payload(_runtime())
    assert result["state"] == "unsupported"
    assert result["components"][0]["state"] == "unsupported"

    monkeypatch.setattr(compatibility, "_backend_version", lambda: None)
    monkeypatch.setattr(compatibility, "_frontend_version", lambda: None)
    result = compatibility.payload(_runtime())
    assert result["state"] == "unverified"
    assert {item["state"] for item in result["components"]} == {"unverified"}


def test_status_payload_includes_compatibility(monkeypatch):
    monkeypatch.setattr(compatibility, "_backend_version", lambda: "0.46.0")
    monkeypatch.setattr(compatibility, "_frontend_version", lambda: "1.59.6")
    payload = status_payload(_runtime())
    assert payload["compatibility"]["state"] == "supported"
    assert payload["compatibility"]["components"][1]["range"] == "=1.59.6"
