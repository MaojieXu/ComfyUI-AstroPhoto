"""Measure model-facing JSON on isolated Streamable HTTP calls. Persist counts only."""

import asyncio
import json
import sys
import tempfile
from collections.abc import Callable
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import Any

from fastmcp import Client
from tests.performance.mcp.management import _sources
from tests.performance.support.reporting import git_identity
from tests.performance.support.runtime import application

from astrophoto.schemas.workflow import Reply
from astrophoto.services.workflow import WorkflowClientRouterService


def _browser() -> WorkflowClientRouterService:
    """Use the production bridge with a deterministic browser reply fixture."""
    tab = {"canvas_id": 1797753600001, "name": "Benchmark", "active": True, "saved": False, "modified": False, "node_count": 0}

    def send(event: str, message: dict[str, object], client: str) -> None:
        """Relay one simulated browser response to the workflow."""
        operation = message["operation"]
        args = message["arguments"]
        assert isinstance(args, dict)
        data: dict[str, object]
        if operation == "create_workflow":
            data = dict(tab)
        else:
            assert args["canvas_id"] == tab["canvas_id"]
            node: dict[str, object] = {"id": 1, "type": "AstroPhotoProbeSource", "pos": [100, 200]}
            if operation == "update_node":
                assert args["node_id"] == node["id"]
                node["title"] = args["title"]
            data = {"node_id": node["id"], "node": node}
        bridge.receive_workflow_reply(
            Reply.model_validate(
                {
                    "request_id": message["request_id"],
                    "client_id": client,
                    "result": {"ok": True, "data": data},
                }
            )
        )

    bridge = WorkflowClientRouterService(send, lambda sid: sid == "benchmark")
    bridge.register_workflow_client("benchmark")
    return bridge


def _totals(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "calls": len(rows),
        "request": sum(row["request"] for row in rows),
        "response": sum(row["response"] for row in rows),
    }


async def _trial(root: Path, encode: Callable[[str], list[int]]) -> dict[str, object]:
    """Record one tool exchange for the token-cost comparison."""
    rows: list[dict[str, Any]] = []

    def cost(value: object) -> int:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        return len(encode(text))

    async with application(root / "data", listener=True, workflow=_browser()) as app:
        async with Client(app.listener.details().url) as client:

            async def call(
                group: str, name: str, /, *, connection: Client[Any] = client, expect_expired: bool = False, **args: object
            ) -> dict[str, Any]:
                discovery = group == "discovery"
                tool = name if discovery else "call_tool"
                params = args if discovery else {"name": name, "arguments": args}
                result = await connection.call_tool(tool, params, raise_on_error=not expect_expired)
                payload: dict[str, Any] | str | None = result.structured_content
                if payload is None:
                    text = result.content[0]
                    assert text.type == "text"
                    payload = text.text
                if expect_expired:
                    assert result.is_error
                    error = payload if isinstance(payload, dict) else json.loads(payload)
                    assert error["error"]["details"]["validation_type"] == "invalid_reference"
                if group == "workflow":
                    assert isinstance(payload, dict)
                    assert payload["ok"], payload["error"]
                rows.append(
                    {
                        "group": group,
                        "operation": name,
                        "category": args.get("category"),
                        "error": result.is_error,
                        "request": cost({"name": tool, "arguments": params}),
                        "response": cost(payload) if isinstance(payload, dict) else len(encode(payload)),
                    }
                )
                if isinstance(payload, dict):
                    return payload
                assert name == "usage_guide" or expect_expired
                return {}

            await call("discovery", "usage_guide")
            categories = await call("discovery", "list_tool_categories")
            discovered = {}
            summaries = {}
            asset_names = []
            definitions = {
                "workflow": ["create_workflow", "add_node", "update_node"],
                "equipment": ["equipment_create", "equipment_list", "equipment_deletion_impact", "equipment_delete"],
                "assets": [
                    "asset_import_preview",
                    "asset_import_commit",
                    "asset_operation_get",
                    "asset_operation_lookup",
                    "asset_operation_list",
                    "asset_search",
                ],
            }
            for category in categories["categories"]:
                key = category["name"]
                items = (await call("discovery", "list_category_tools", category=key))["tools"]
                assert items and all(set(item) == {"name", "description", "readOnly"} for item in items)
                summaries[key] = rows[-1]
                if key == "assets":
                    asset_names = [item["name"] for item in items]
                discovered[key] = len(items)
                if key in definitions:
                    selected = await call("discovery", "list_category_tools", category=key, names=definitions[key])
                    assert [item["name"] for item in selected["tools"]] == definitions[key]
                    assert all("inputSchema" in item and "outputSchema" not in item for item in selected["tools"])

            # Independent probes do not contribute to the combined business workload.
            summary = summaries["assets"]
            full = await client.call_tool("list_category_tools", {"category": "assets", "names": asset_names, "include_output": True})
            assert full.structured_content is not None
            assert [item["name"] for item in full.structured_content["tools"]] == asset_names
            assert all("outputSchema" in item for item in full.structured_content["tools"])
            # The former API returned all definitions for the category-only request.
            scenarios = {
                "legacy_projection": _totals([{"request": summary["request"], "response": cost(full.structured_content)}]),
                "summary": _totals([summary]),
            }
            for task, names in {
                "search": ["asset_search"],
                "import": ["asset_import_preview", "asset_import_commit", "asset_operation_get"],
            }.items():
                args = {"category": "assets", "names": names}
                result = await client.call_tool("list_category_tools", args)
                payload = result.structured_content
                assert payload is not None
                assert [item["name"] for item in payload["tools"]] == names
                assert all("inputSchema" in item and "outputSchema" not in item for item in payload["tools"])
                detail = {"request": cost({"name": "list_category_tools", "arguments": args}), "response": cost(payload)}
                scenarios[task] = _totals([summary, detail])
                scenarios[task + "_known_names"] = _totals([detail])

            tab = await call("workflow", "create_workflow", name="Benchmark")
            canvas = tab["data"]["canvas_id"]
            added = await call("workflow", "add_node", canvas_id=canvas, type="AstroPhotoProbeSource", position=[100, 200])
            updated = await call("workflow", "update_node", canvas_id=canvas, node_id=added["data"]["node_id"], title="Test")
            assert updated["data"]["node"]["title"] == "Test"

            for index in range(2):
                await call("equipment", "equipment_create", name=f"Camera {index}", product_name="ASI", equipment_type="camera")
            first = await call("equipment", "equipment_list", limit=1)
            second = await call("equipment", "equipment_list", limit=1, after=first["next_cursor"])
            target = second["items"][0]["id"]
            assert target != first["items"][0]["id"]
            impact = await call("delete", "equipment_deletion_impact", id=target)
            deleted = await call(
                "delete", "equipment_delete", id=target, expected_version=impact["row_version"], confirmation=impact["confirmation"]
            )
            assert deleted["id"] == target

            source = _sources(root / "images")[0]
            plan = await call("assets", "asset_import_preview", media_type="image", paths=[str(source)])
            assert plan["state"] == "ready"
            accepted = await call("assets", "asset_import_commit", preview_id=plan["preview_id"])
            # Ignore the acceptance ID until lookup independently recovers it.
            found = await call("recovery", "asset_operation_lookup", preview_id=plan["preview_id"])
            assert found["operation_id"] == accepted["operation_id"]
            async with asyncio.timeout(30):
                while True:
                    receipt = await call("assets", "asset_operation_get", operation_id=found["operation_id"])
                    if receipt["status"] not in ("queued", "running"):
                        break
                    await asyncio.sleep(0.05)
            assert receipt["status"] == "completed" and receipt["created_count"] == 1
            page = await call("assets", "asset_search", limit=1)
            assert page["total"] == 1
            protocol = client.protocol_version
            async with Client(app.listener.details().url, mode="legacy") as fresh:
                await call("session_change", "asset_operation_lookup", connection=fresh, expect_expired=True, preview_id=plan["preview_id"])
                history = await call("session_change", "asset_operation_list", connection=fresh, kind="import")
                assert [item["operation_id"] for item in history["items"]] == [found["operation_id"]]
                checked = await call("session_change", "asset_operation_get", connection=fresh, operation_id=found["operation_id"])
                assert checked["status"] == "completed"
                recovery_protocol = fresh.protocol_version
    groups = {group: _totals([row for row in rows if row["group"] == group]) for group in sorted({row["group"] for row in rows})}
    return {
        "protocol": protocol,
        "assets_discovery": scenarios,
        "recovery_protocol": recovery_protocol,
        "discovered": discovered,
        "totals": _totals(rows),
        "groups": groups,
        "rows": rows,
    }


def measure(runs: int, encoding: str, tokenizer_site: Path | None) -> dict[str, Any]:
    if tokenizer_site:
        sys.path.append(str(tokenizer_site.resolve(strict=True)))
    try:
        tiktoken = import_module("tiktoken")
    except ImportError as exc:
        raise SystemExit("Token counting needs tiktoken. Supply a compatible --tokenizer-site.") from exc
    codec = tiktoken.get_encoding(encoding)
    trials = []
    root = Path(__file__).resolve().parents[3] / ".artifact"
    root.mkdir(exist_ok=True)
    for _ in range(runs):
        with tempfile.TemporaryDirectory(dir=root, prefix="mcp-tokens-") as folder:
            trials.append(asyncio.run(_trial(Path(folder), codec.encode_ordinary)))
    return {
        "encoding": encoding,
        "tiktoken": version("tiktoken"),
        "fastmcp": version("fastmcp"),
        "transport": "streamable-http",
        "browser": "simulated",
        "git": git_identity(),
        "trials": trials,
    }
