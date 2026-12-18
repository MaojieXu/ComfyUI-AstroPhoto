"""Offline checks only: synthetic files, no host, MCP or network."""

import json
from types import SimpleNamespace

import pytest
from tests_new.support.host import joint


def test_only_expected_assets_are_published_and_verified(tmp_path, monkeypatch):
    source = tmp_path / "source"
    run = tmp_path / "run"
    (source / "assets").mkdir(parents=True)
    (source / "main.js").write_bytes(b"export {}")
    (source / "old.js").write_bytes(b"stale")
    (source / "assets/main.css").write_bytes(b"body{}")
    joint.stage_assets(source, run)
    web = run / joint.WEB
    assert not (web / "old.js").exists()
    (source / "main.js").write_bytes(b"next build")
    assert (web / "main.js").read_bytes() == b"export {}"
    paths = [joint.PREFIX + "main.js"]

    def fetch(path):
        if path == "/api/extensions":
            return json.dumps(paths).encode()
        return (web / path.removeprefix(joint.PREFIX)).read_bytes()

    monkeypatch.setattr(joint, "_fetch", fetch)
    assert joint.verify_assets(run)["entry"] == paths[0]
    (web / "assets/main.css").write_bytes(b"stale")
    with pytest.raises(RuntimeError, match="main.css"):
        joint.verify_assets(run)
    paths.append(joint.PREFIX + "old.js")
    with pytest.raises(RuntimeError, match="entry list"):
        joint.verify_assets(run)


def test_incomplete_build_never_creates_web_directory(tmp_path):
    (tmp_path / "main.js").write_bytes(b"export {}")
    with pytest.raises(ValueError, match="main.css"):
        joint.stage_assets(tmp_path, tmp_path / "run")
    assert not (tmp_path / "run" / joint.WEB).exists()


def test_stale_window_refused_before_mcp(tmp_path, monkeypatch):
    import psutil

    ready = {
        "root": str(tmp_path / ".astrophoto"),
        "mcp_url": joint.MCP_URL,
        "origin": "http://127.0.0.1:18188",
        "assets": {"entry": "main.js"},
        "runtime": "original",
        "instance": "original-db",
        "pid": 123,
    }
    (tmp_path / "ready.json").write_text(json.dumps(ready), encoding="utf-8")
    ports = [18188]

    def connections(kind):
        return [SimpleNamespace(status=psutil.CONN_LISTEN, laddr=SimpleNamespace(ip="127.0.0.1", port=port)) for port in ports]

    monkeypatch.setattr(psutil, "Process", lambda pid: SimpleNamespace(net_connections=connections))
    monkeypatch.setattr(joint, "_fetch", lambda *_: b'{"runtime_id":"changed"}')
    with pytest.raises(RuntimeError, match="both ports"):
        joint.check_target(tmp_path)
    ports.append(8766)
    with pytest.raises(RuntimeError, match="identity changed"):
        joint.check_target(tmp_path)
    (tmp_path / "CLOSE").touch()
    with pytest.raises(RuntimeError, match="closing"):
        joint.check_target(tmp_path)
