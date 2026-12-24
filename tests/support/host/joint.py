"""Batch 2 helpers. Only use against a currently running isolated joint window."""

import argparse
import asyncio
import hashlib
import http.client
import json
import re
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tests.support.host.environment import E2E, HTTP_PORT, MCP_PORT, MCP_URL, PROJECT
from tests.support.host.environment import LOOPBACK as HOST
from tests.support.postgres import open_postgres_connection

WEB = Path("host/custom_nodes/isolated/web")
ASSETS = ("main.js", "assets/main.css")
PREFIX = "/extensions/isolated/"


def stage_assets(source: Path, run: Path) -> None:
    """Snapshot the two Vite outputs, never the whole shared build directory."""
    from astrophoto.core.filesystem.paths import resolve_checked_path

    inputs = [resolve_checked_path(source / name) for name in ASSETS]
    for path in inputs:
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or empty isolated frontend asset: {path}")
    web = resolve_checked_path(run / WEB)
    (web / "assets").mkdir(parents=True)
    hashes = {}
    for name, path in zip(ASSETS, inputs, strict=True):
        data = path.read_bytes()
        (web / name).write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    for name, path in zip(ASSETS, inputs, strict=True):
        if not path.stat().st_size or hashlib.sha256(path.read_bytes()).hexdigest() != hashes[name]:
            raise RuntimeError("Frontend build changed while staging")
    (run / "build.json").write_text(json.dumps(hashes), encoding="utf-8")


def _fetch(path: str, headers: dict[str, str] | None = None) -> bytes:
    with closing(http.client.HTTPConnection(HOST, HTTP_PORT, timeout=5)) as connection:
        connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Unexpected HTTP {response.status} for {path}")
        return response.read()


def verify_assets(run: Path) -> dict:
    expected = json.loads((run / "build.json").read_text(encoding="utf-8"))
    registered = [path for path in json.loads(_fetch("/api/extensions")) if path.startswith(PREFIX)]
    if registered != [PREFIX + "main.js"]:
        raise RuntimeError("Unexpected isolated extension entry list")
    for name in ASSETS:
        served = hashlib.sha256(_fetch(PREFIX + name)).hexdigest()
        if served != expected[name]:
            raise RuntimeError(f"Unexpected served content for {name}")
    return {"entry": registered[0], "sha256": expected}


def check_target(run: Path) -> dict:
    """Verify host ownership before starting the joint probe."""
    import psutil

    from astrophoto.core.filesystem.paths import resolve_checked_path

    ready = json.loads(resolve_checked_path(run / "ready.json").read_bytes())
    if (run / "CLOSE").exists() or (run / "joint.json").exists():
        raise RuntimeError("Window is closing or closed")
    if (
        Path(ready["root"]) != run / ".astrophoto"
        or ready["mcp_url"] != MCP_URL
        or ready["origin"] != f"http://{HOST}:{HTTP_PORT}"
        or not ready.get("assets")
    ):
        raise RuntimeError("Invalid joint handoff")
    ports = {
        c.laddr.port
        for c in psutil.Process(ready["pid"]).net_connections(kind="tcp")
        if c.status == psutil.CONN_LISTEN and c.laddr.ip == HOST
    }
    if not {HTTP_PORT, MCP_PORT}.issubset(ports):
        raise RuntimeError("The isolated host no longer owns both ports")
    headers = {"X-AstroPhoto-Local": "1"}
    status = json.loads(_fetch("/api/astrophoto/v1/status", headers))
    if status["runtime_id"] != ready["runtime"] or status["storage"]["instance_id"] != ready["instance"]:
        raise RuntimeError("Target identity changed")
    headers["X-AstroPhoto-Runtime-ID"] = ready["runtime"]
    details = json.loads(_fetch("/api/astrophoto/v1/mcp", headers))
    if details["status"] != "running" or details["url"] != MCP_URL:
        raise RuntimeError("MCP listener unavailable")
    return ready


async def operate(run: Path, action: str, value: str | None, version: int | None) -> dict:
    """Exercise a joint host operation and inspect its persisted result."""
    from fastmcp import Client
    from fastmcp.skills import SkillsClientExtension

    target = check_target(run)
    evidence = {"runtime": target["runtime"], "instance": target["instance"], "action": action}
    async with Client(MCP_URL, extensions=[SkillsClientExtension()]) as client:
        if action == "discover":
            guide = await client.call_tool("usage_guide", {})
            categories = (await client.call_tool("list_tool_categories", {})).structured_content
            tools = sorted(tool.name for tool in await client.list_tools())
            if tools != ["call_tool", "list_category_tools", "list_tool_categories", "usage_guide"]:
                raise RuntimeError("Unexpected public tools")
            if "probe" not in guide.content[0].text or [item["name"] for item in categories["categories"]] != ["probe"]:
                raise RuntimeError("Unexpected guide or category list")
            catalog = (await client.call_tool("list_category_tools", {"category": "probe"})).structured_content
            if sorted(tool["name"] for tool in catalog["tools"]) != ["probe_get", "probe_set"]:
                raise RuntimeError("Unexpected probe operations")
            uri = "skill://astrophoto-management/SKILL.md"
            if [s.uri for s in await client.list_skills()] != [uri] or "list_category_tools" not in (await client.read_resource(uri))[
                0
            ].text:
                raise RuntimeError("Missing management guide")
            evidence.update(tools=tools, categories=categories, catalog=catalog, skill_uri=uri)
        payload = {"name": "probe_get"}
        if action == "set":
            payload = {"name": "probe_set", "arguments": {"value": value, "expected_version": version}}
        result = await client.call_tool("call_tool", payload, raise_on_error=False)
        evidence.update(request=payload, is_error=result.is_error, result=json.loads(result.content[0].text))
    with open_postgres_connection(run / ".astrophoto") as db:
        current = db.execute("SELECT library_instance_id FROM storage_identity WHERE library_identity_id=1").fetchone()[0]
        if current != target["instance"]:
            raise RuntimeError("Database identity changed")
        record = db.execute("SELECT value,row_version FROM harness.probe WHERE id=1").fetchone()
        evidence["database"] = {"value": record[0], "row_version": record[1]}
    return evidence


def main():
    """Run the isolated host probe and report its evidence."""
    sys.path.insert(0, str(PROJECT / "src"))
    from tests.support.probe import ProbeUpdate

    from astrophoto.core.filesystem.operations import write_atomic_json
    from astrophoto.core.filesystem.paths import resolve_checked_path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", help="joint-<id> printed by verify_lifecycle.py joint")
    parser.add_argument("action", choices=["discover", "get", "set", "close"])
    parser.add_argument("--value")
    parser.add_argument("--expected-version", type=int)
    args = parser.parse_args()
    if not re.fullmatch(r"joint-[0-9a-f]{10}", args.run):
        parser.error("Expected a joint run name, not a path")
    run = resolve_checked_path(E2E / args.run)
    if args.action == "set":
        ProbeUpdate(value=args.value, expected_version=args.expected_version)
    elif args.value is not None or args.expected_version is not None:
        parser.error("Only set accepts a value and expected version")
    if args.action == "close":
        if not (run / "ready.json").is_file() or (run / "joint.json").exists():
            parser.error("No open window")
        (run / "CLOSE").touch(exist_ok=False)
        return
    evidence = asyncio.run(operate(run, args.action, args.value, args.expected_version))
    write_atomic_json(run / f"{args.action}-{uuid4().hex[:10]}.json", evidence, should_replace_destination=False)
    print(json.dumps(evidence, ensure_ascii=False))
    if evidence["is_error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
