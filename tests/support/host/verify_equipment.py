"""Opt-in ComfyUI equipment verification. Writes are confined to a new isolated root."""

import argparse
import asyncio
import json
from pathlib import Path
from uuid import uuid4

import aiohttp
import httpx
from fastmcp import Client
from tests.support.equipment import call as tool
from tests.support.host.environment import E2E, PROJECT, prepare
from tests.support.host.verify_isolation import LOCAL, database, endpoint, host, owner, production, target, url
from tests.support.postgres import open_postgres_connection


async def inspect_instance(http, mcp, data, evidence):
    """Compare the isolated equipment API with its persistent state."""
    base = endpoint(data)
    assert owner(data["ports"]) == data["pid"]
    assert database(Path(data["root"]), formal=True) == data["instance"]
    with open_postgres_connection(Path(data["root"])) as db:
        tables = {row[0] for row in db.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")}
        assert {"storage_identity", "equipment", "equipment_setups", "equipment_setup_members"} <= tables
        assert not db.execute("SELECT 1 FROM pg_constraint WHERE contype='f' AND NOT convalidated").fetchall()
    status = (await http.get(base + "/status", headers=LOCAL)).raise_for_status().json()
    assert status["status"] == "ready" and status["mcp"]["status"] == "running"
    assert status["runtime_id"] == data["runtime"] and status["storage"]["instance_id"] == data["instance"]
    assert all(status["capabilities"][key]["available"] for key in ("equipment", "equipment_setups"))
    assert (await http.get(base + "/test/probe", headers=target(data))).status_code == 404
    public = sorted(op.name for op in await mcp.list_tools())
    assert public == ["call_tool", "list_category_tools", "list_tool_categories", "usage_guide"]
    categories = (await mcp.call_tool("list_tool_categories", {})).structured_content["categories"]
    assert [c["name"] for c in categories] == ["equipment"]
    tools = (await mcp.call_tool("list_category_tools", {"category": "equipment"})).structured_content["tools"]
    assert len(tools) == 14
    assert (await mcp.call_tool("equipment_list", {}, raise_on_error=False)).is_error
    totals = {}
    for path, operation in (("/equipment", "list"), ("/equipment-setups", "setup_list")):
        page = (await http.get(base + path, headers=target(data))).raise_for_status().json()
        request_id = page.pop("request_id")
        assert page == await tool(mcp, operation)
        totals[operation] = {"total": page["total"], "request_id": request_id}
    evidence.update(
        status=status["status"],
        capabilities=status["capabilities"],
        tables=sorted(tables),
        public=public,
        operations=[op["name"] for op in tools],
        pages=totals,
        loaded=data.get("loaded"),
    )


async def mutate_isolated(http, mcp, data, evidence):
    assert Path(data["root"]).parent.parent == E2E and data["ports"] == [18188, 8766]
    assert all(page["total"] == 0 for page in evidence["pages"].values())
    base = endpoint(data)
    headers = target(data)
    ids = {}
    for kind, names in (
        ("camera", ["Main", "Backup"]),
        ("primary_optics", ["P"]),
        ("optical_accessory", ["A", "B"]),
        ("filter", ["Ha", "SII"]),
        ("other", ["X"]),
    ):
        for name in names:
            response = await http.post(
                base + "/equipment",
                headers=headers,
                json={"name": name, "equipment_type": kind, "product_name": "ASI2600" if kind == "camera" else name},
            )
            assert response.status_code == 201
            item = response.json()
            assert item.pop("request_id") == response.headers["X-Request-ID"]
            assert type(item["id"]) is int and item["id"] > 0
            ids[name] = item["id"]
            assert await tool(mcp, "get", id=item["id"]) == item
    async with aiohttp.ClientSession() as session, session.ws_connect(f"http://127.0.0.1:{data['ports'][0]}/ws") as ws:
        group = await tool(
            mcp,
            "setup_create",
            name="Night",
            camera="main",
            primary_optics_id=ids["P"],
            optical_accessory_ids=[ids["A"], ids["B"]],
            filter_ids=[ids["Ha"], ids["SII"]],
            other_ids=[ids["X"]],
        )
        async with asyncio.timeout(10):
            while True:
                message = await ws.receive_json()
                if message["type"] == "astrophoto.resources.changed":
                    assert message["data"] == {"runtime_id": data["runtime"], "instance_id": data["instance"], "scope": "equipment"}
                    evidence["event"] = message
                    break
    path = base + "/equipment-setups/" + str(group["id"])
    edited = (
        (await http.patch(path, headers=headers, json={"expected_version": 1, "optical_accessory_ids": [ids["B"], ids["A"]]}))
        .raise_for_status()
        .json()
    )
    evidence["edit_request"] = edited.pop("request_id")
    assert edited["summary"]["accessories"] == ["B", "A"] and edited["row_version"] == 2
    stale = await mcp.call_tool(
        "call_tool",
        {"name": "equipment_setup_update", "arguments": {"id": group["id"], "expected_version": 1, "notes": "stale"}},
        raise_on_error=False,
    )
    assert stale.is_error
    error = json.loads(stale.content[0].text)
    assert error["error"]["code"] == "REVISION_CONFLICT"
    assert await tool(mcp, "setup_get", name=" NIGHT ") == edited
    assert type(group["id"]) is int and group["id"] > 0
    assert (await tool(mcp, "get", name="Main"))["id"] == ids["Main"]
    assert (await tool(mcp, "usage", name="Main"))["items"][0]["id"] == group["id"]
    assert (await tool(mcp, "setup_usage", name="Night"))["items"] == []
    assert (await tool(mcp, "deletion_impact", name="Main"))["blockers"] == ["equipment_setup"]
    copy = await tool(mcp, "setup_create", name="Copy", camera_id=ids["Main"])
    impact = await tool(mcp, "setup_deletion_impact", name="Copy")
    assert type(impact["confirmation"]) is int
    impact = (await http.get(base + "/equipment-setups/" + str(copy["id"]) + "/deletion-impact", headers=headers)).raise_for_status().json()
    deleted = await http.request(
        "DELETE",
        base + "/equipment-setups/" + str(copy["id"]),
        headers=headers,
        json={"expected_version": 1, "confirmation": impact["confirmation"]},
    )
    assert deleted.status_code == 204 and not deleted.content
    assert (await tool(mcp, "get", id=ids["Main"]))["usage_summary"] == [{"id": group["id"], "name": "Night"}]
    evidence.update(ids=ids, group_id=group["id"], revision=2, conflict_request=error["request_id"], delete_status=204)
    return edited


async def verify(run, mode, report):
    async with httpx.AsyncClient(trust_env=False, timeout=10) as http:
        if mode == "production":
            await production(report)
            data = {**report, "ports": [8188, 8765], "root": PROJECT / ".artifact/dev-home/.astrophoto"}
            async with Client(url(data)) as mcp:
                await inspect_instance(http, mcp, data, report)
            return
        prepared = prepare(run, "equipment")
        with host(run, "equipment", prepared, report) as data:
            async with Client(url(data)) as mcp:
                await inspect_instance(http, mcp, data, report)
                saved = await mutate_isolated(http, mcp, data, report)
        with host(run, "equipment-reopen", prepared, report) as reopened:
            assert reopened["instance"] == data["instance"] and reopened["runtime"] != data["runtime"]
            async with Client(url(reopened)) as mcp:
                await inspect_instance(http, mcp, reopened, report.setdefault("reopen", {}))
                actual = (
                    (await http.get(endpoint(reopened) + "/equipment-setups/" + str(saved["id"]), headers=target(reopened)))
                    .raise_for_status()
                    .json()
                )
                actual.pop("request_id")
                assert actual == saved == await tool(mcp, "setup_get", id=saved["id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("isolated", "production"))
    mode = parser.parse_args().mode
    if not __debug__:
        raise RuntimeError("Acceptance requires assertions")
    run = E2E / f"equipment-{mode}-{uuid4().hex[:10]}"
    run.mkdir(parents=True)
    print(run, flush=True)
    report = {"passed": False}
    try:
        asyncio.run(verify(run, mode, report))
        report["passed"] = True
    finally:
        (run / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(report)
