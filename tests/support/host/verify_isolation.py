"""Opt-in Windows Phase 0 checks: pair or production. Never write to the development instance."""

import argparse
import asyncio
import json
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import httpx
import psutil
from fastmcp import Client
from filelock import FileLock
from tests.support.host.environment import (
    E2E,
    EQUIPMENT_MODES,
    MANAGED_PORTS,
    MEDIA_IMPORT_MODES,
    PAIR_PORTS,
    PROJECT,
    check_port,
    child_command,
    prepare,
)
from tests.support.postgres import open_postgres_connection

LOOPBACK = "127.0.0.1"
PREFIX = "/api/astrophoto/v1"
LOCAL = {"X-AstroPhoto-Local": "1"}
RUNTIME = "X-AstroPhoto-Runtime-ID"
INSTANCE = "X-AstroPhoto-Instance-ID"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def database(root, *, formal=False):
    """Check the database identity of the isolated host."""
    with open_postgres_connection(root) as db:
        identity = db.execute("SELECT library_instance_id FROM storage_identity WHERE library_identity_id=1").fetchone()[0]
        assert identity == read(root / "database/identity.json")["instance_id"]
        if formal:
            assert db.execute("SELECT count(*) FROM pg_tables WHERE tablename='probe'").fetchone()[0] == 0
            return identity
        value, version = db.execute("SELECT value,row_version FROM harness.probe WHERE id=1").fetchone()
        return identity, {"value": value, "row_version": version}


def owner(ports):
    listeners = {
        item.laddr.port: item.pid
        for item in psutil.net_connections(kind="tcp")
        if item.status == psutil.CONN_LISTEN and item.laddr.ip == LOOPBACK and item.laddr.port in ports
    }
    assert set(listeners) == set(ports) and len(set(listeners.values())) == 1, listeners
    return listeners[ports[0]]


@contextmanager
def host(run, mode, prepared, report):
    base, env = prepared
    ports = MANAGED_PORTS[mode]
    for port in ports:
        check_port((LOOPBACK, port))
    with (run / f"{mode}.log").open("wb") as log:
        process = subprocess.Popen(
            child_command(mode), cwd=base, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW
        )
        try:
            ready = run / f"{mode}-ready.json"
            deadline = time.monotonic() + 90
            while not ready.exists():
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(f"Startup failed, inspect {log.name}")
                time.sleep(0.15)
            data = read(ready)
            assert data["pid"] == owner(ports)
            assert Path(data["root"]) == run / ".astrophoto"
            assert data["ports"] == list(ports)
            yield data
        finally:
            (run / f"{mode}-stop").touch()
            try:
                process.wait(timeout=45)
            except subprocess.TimeoutExpired:
                child = psutil.Process(process.pid)
                for descendant in child.children(recursive=True):
                    descendant.terminate()
                process.terminate()
                process.wait(timeout=10)
                raise
    assert process.returncode == 0, log.name
    for port in ports:
        check_port((LOOPBACK, port))
    with FileLock(run / ".astrophoto.lock", timeout=0):
        final = read(run / f"{mode}.json")
        if mode in EQUIPMENT_MODES or mode in MEDIA_IMPORT_MODES:
            current, record = database(run / ".astrophoto", formal=True), None
        else:
            current, record = database(run / ".astrophoto")
        assert current == final["instance"]
    report[mode] = {
        "storage": final["after_main"],
        "listener": final["listener_after_main"],
        "runtime": final["runtime"],
        "instance": current,
        "record": record,
        "ports_rebound": list(ports),
        "lock_reacquired": True,
    }
    if mode == "pair-a":
        assert final["drain"]["blocked_until_release"] and final["drain"]["lock_reacquired_in_process"]
        assert record == final["drain"]["commit"] == {"value": "controlled", "row_version": 3}


def target(data):
    return {**LOCAL, RUNTIME: data["runtime"], INSTANCE: data["instance"]}


def endpoint(data):
    return f"http://{LOOPBACK}:{data['ports'][0]}{PREFIX}"


def url(data):
    return f"http://{LOOPBACK}:{data['ports'][1]}/mcp"


async def verify_record(http, data, expected):
    assert owner(data["ports"]) == data["pid"]
    status = (await http.get(endpoint(data) + "/status", headers=LOCAL)).raise_for_status().json()
    assert status["runtime_id"] == data["runtime"] and status["storage"]["instance_id"] == data["instance"]
    details = (await http.get(endpoint(data) + "/mcp", headers=target(data))).raise_for_status().json()
    assert details["url"] == url(data)
    response = (await http.get(endpoint(data) + "/test/probe", headers=target(data))).raise_for_status().json()
    response.pop("request_id")
    async with Client(url(data)) as mcp:
        assert "probe" in (await mcp.call_tool("usage_guide", {})).content[0].text
        categories = (await mcp.call_tool("list_tool_categories", {})).structured_content
        assert [item["name"] for item in categories["categories"]] == ["probe"]
        result = await mcp.call_tool("call_tool", {"name": "probe_get"})
    assert database(Path(data["root"])) == (data["instance"], expected)
    assert response == result.structured_content == expected


async def reject(http, destination, headers, stage, version=1):
    response = await http.patch(
        endpoint(destination) + "/test/probe", headers=headers, json={"value": "wrong", "expected_version": version}
    )
    error = response.json()["error"]
    assert response.status_code == 409 and error["code"] == "TARGET_INSTANCE_MISMATCH" and error["stage"] == stage
    return {"http": response.status_code, "stage": stage, "request_id": response.headers["X-Request-ID"]}


async def pair(run, report):
    aroot, broot = run.with_name(run.name + "-a"), run.with_name(run.name + "-b")
    before = {"value": "before", "row_version": 1}
    left = {"value": "only-a", "row_version": 2}
    right = {"value": "only-b", "row_version": 2}
    for port in (*PAIR_PORTS["pair-a"], *PAIR_PORTS["pair-b"]):
        check_port((LOOPBACK, port))
    for root in (aroot, broot):
        root.mkdir()
    async with httpx.AsyncClient(trust_env=False, timeout=10) as http:
        with host(aroot, "pair-a", prepare(aroot, "pair-a"), report) as a:
            prepared = prepare(broot, "pair-b")
            with host(broot, "pair-b", prepared, report) as b:
                assert a["instance"] != b["instance"] and a["runtime"] != b["runtime"]
                await asyncio.gather(verify_record(http, a, before), verify_record(http, b, before))
                report["rejects"] = [
                    await reject(http, b, target(a), "check_runtime"),
                    await reject(http, b, {**target(b), INSTANCE: a["instance"]}, "check_instance"),
                    await reject(http, a, {**target(a), INSTANCE: b["instance"]}, "check_instance"),
                ]
                async with Client(url(a)) as client:
                    result = await client.call_tool(
                        "call_tool", {"name": "probe_set", "arguments": {"value": "only-a", "expected_version": 1}}
                    )
                    assert result.structured_content == left
                await verify_record(http, b, before)
                (
                    await http.patch(endpoint(b) + "/test/probe", headers=target(b), json={"value": "only-b", "expected_version": 1})
                ).raise_for_status()
                await asyncio.gather(verify_record(http, a, left), verify_record(http, b, right))
                report["concurrent_hosts"] = {"a": left, "b": right}
            assert report["pair-b"]["record"] == right
            with host(broot, "pair-reopen", prepared, report) as reopened:
                assert reopened["instance"] == b["instance"] and reopened["runtime"] != b["runtime"]
                report["rejects"].append(await reject(http, reopened, target(b), "check_runtime", version=2))
                await asyncio.gather(verify_record(http, a, left), verify_record(http, reopened, right))


async def production(report):
    # Never send a valid mutation, even if a test route was accidentally exposed.
    ports = (8188, 8765)
    pid = owner(ports)
    identity = database(PROJECT / ".artifact/dev-home/.astrophoto", formal=True)
    async with httpx.AsyncClient(trust_env=False, timeout=10) as http:
        base = f"http://{LOOPBACK}:8188{PREFIX}"
        status = (await http.get(base + "/status", headers=LOCAL)).raise_for_status().json()
        assert status["storage"]["instance_id"] == identity
        headers = {**LOCAL, RUNTIME: status["runtime_id"], INSTANCE: identity}
        details = (await http.get(base + "/mcp", headers=headers)).raise_for_status().json()
        assert details["url"] == f"http://{LOOPBACK}:8765/mcp"
        report.update(pid=pid, instance=identity, runtime=status["runtime_id"])
        for prefix in (PREFIX, "/astrophoto/v1"):
            for method in ("GET", "PATCH"):
                response = await http.request(method, f"http://{LOOPBACK}:8188{prefix}/test/probe", headers=headers)
                # ComfyUI's catch-all static resource can return 405 for unknown PATCH paths.
                control = await http.request(method, f"http://{LOOPBACK}:8188{prefix}/test/{uuid4().hex}", headers=headers)
                allowed = sorted(item.strip() for item in response.headers.get("allow", "").split(",") if item)
                report[method + " " + prefix] = {"status": response.status_code, "control": control.status_code, "allow": allowed}
                assert response.status_code == control.status_code
                assert response.status_code in ((404,) if method == "GET" else (404, 405))
                assert allowed == sorted(item.strip() for item in control.headers.get("allow", "").split(",") if item)
                assert "PATCH" not in allowed and "X-Request-ID" not in response.headers
    assert owner(ports) == pid
    async with Client(details["url"]) as client:
        guide = (await client.call_tool("usage_guide", {})).content[0].text
        categories = (await client.call_tool("list_tool_categories", {})).structured_content["categories"]
        tools = [t.name for t in await client.list_tools()]
        assert "probe" not in guide.lower() and all(c["name"] != "probe" for c in categories)
        assert not {"probe_set", "probe_get"}.intersection(tools)
        report.update(tools=tools, categories=categories)
        for name, args in (
            ("list_category_tools", {"category": "probe"}),
            ("probe_get", {}),
            ("probe_set", {}),
            ("call_tool", {"name": "probe_get"}),
            ("call_tool", {"name": "probe_set"}),
        ):
            result = await client.call_tool(name, args, raise_on_error=False)
            code = json.loads(result.content[0].text)["error"]["code"]
            assert result.is_error and code == ("UNKNOWN_CATEGORY" if name == "list_category_tools" else "UNKNOWN_TOOL")
            report[name + ":" + args.get("name", "")] = code


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("pair", "production"))
    mode = parser.parse_args().mode
    if not __debug__:
        raise RuntimeError("Acceptance requires assertions")
    sys.path.insert(0, str(PROJECT / "src"))
    from astrophoto.core.filesystem.paths import resolve_checked_path

    directory = resolve_checked_path(E2E / f"{mode}-{uuid4().hex[:10]}")
    directory.mkdir(parents=True)
    print(directory, flush=True)
    evidence = {"passed": False}
    try:
        asyncio.run(pair(directory, evidence) if mode == "pair" else production(evidence))
        evidence["passed"] = True
    finally:
        (directory / "result.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(evidence)
