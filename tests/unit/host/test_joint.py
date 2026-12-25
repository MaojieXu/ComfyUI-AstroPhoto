"""Offline checks only: synthetic files, no host, MCP or network."""

import json
from types import SimpleNamespace

import pytest
from tests.support.host import joint


def test_only_expected_assets_are_published_and_verified(tmp_path, monkeypatch):
    source_bundle_directory = tmp_path / "source"
    staged_run_directory = tmp_path / "run"
    (source_bundle_directory / "assets").mkdir(parents=True)
    (source_bundle_directory / "main.js").write_bytes(b"export {}")
    (source_bundle_directory / "old.js").write_bytes(b"stale")
    (source_bundle_directory / "assets/main.css").write_bytes(b"body{}")
    joint.stage_frontend_assets(source_bundle_directory, staged_run_directory)
    staged_web_directory = staged_run_directory / joint.STAGED_WEB_DIRECTORY
    assert not (staged_web_directory / "old.js").exists()
    (source_bundle_directory / "main.js").write_bytes(b"next build")
    assert (staged_web_directory / "main.js").read_bytes() == b"export {}"
    asset_entry_paths = [joint.EXTENSION_ROUTE_PREFIX + "main.js"]

    def fetch_extension_asset(asset_request_path):
        """Serve one extension asset request from the staged bundle.

        Args:
            asset_request_path: Request path received from the extension listing client.
        """
        if asset_request_path == "/api/extensions":
            return json.dumps(asset_entry_paths).encode()
        return (staged_web_directory / asset_request_path.removeprefix(joint.EXTENSION_ROUTE_PREFIX)).read_bytes()

    monkeypatch.setattr(joint, "_fetch_http_response_bytes", fetch_extension_asset)
    assert joint.verify_staged_assets(staged_run_directory)["entry"] == asset_entry_paths[0]
    (staged_web_directory / "assets/main.css").write_bytes(b"stale")
    with pytest.raises(RuntimeError, match="main.css"):
        joint.verify_staged_assets(staged_run_directory)
    asset_entry_paths.append(joint.EXTENSION_ROUTE_PREFIX + "old.js")
    with pytest.raises(RuntimeError, match="entry list"):
        joint.verify_staged_assets(staged_run_directory)


def test_incomplete_build_never_creates_web_directory(tmp_path):
    (tmp_path / "main.js").write_bytes(b"export {}")
    with pytest.raises(ValueError, match="main.css"):
        joint.stage_frontend_assets(tmp_path, tmp_path / "run")
    assert not (tmp_path / "run" / joint.STAGED_WEB_DIRECTORY).exists()


def test_stale_window_refused_before_mcp(tmp_path, monkeypatch):
    import psutil

    ready_status_payload = {
        "root": str(tmp_path / ".astrophoto"),
        "mcp_url": joint.MCP_LISTENER_URL,
        "origin": "http://127.0.0.1:18188",
        "assets": {"entry": "main.js"},
        "runtime": "original",
        "instance": "original-db",
        "pid": 123,
    }
    (tmp_path / "ready.json").write_text(json.dumps(ready_status_payload), encoding="utf-8")
    listening_port_numbers = [18188]

    def list_process_connections(**connection_query_options):
        """Return the listening sockets reported by the process test double.

        Args:
            connection_query_options: Keyword options forwarded by the socket query double.
        """

        _ = connection_query_options
        return [
            SimpleNamespace(
                status=psutil.CONN_LISTEN,
                laddr=SimpleNamespace(ip="127.0.0.1", port=listening_port_number),
            )
            for listening_port_number in listening_port_numbers
        ]

    monkeypatch.setattr(
        psutil,
        "Process",
        lambda current_process_identifier: SimpleNamespace(net_connections=list_process_connections),
    )
    monkeypatch.setattr(joint, "_fetch_http_response_bytes", lambda *_: b'{"runtime_id":"changed"}')
    with pytest.raises(RuntimeError, match="both ports"):
        joint.validate_joint_target(tmp_path)
    listening_port_numbers.append(8766)
    with pytest.raises(RuntimeError, match="identity changed"):
        joint.validate_joint_target(tmp_path)
    (tmp_path / "CLOSE").touch()
    with pytest.raises(RuntimeError, match="closing"):
        joint.validate_joint_target(tmp_path)
