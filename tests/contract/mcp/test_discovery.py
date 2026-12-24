import asyncio
import json
import logging

from fastmcp import Client
from tests.support.mcp import failure, sample_operation
from tests.support.probe import Probe, ProbeUpdate, Record
from tests.support.probe_adapters import operations

from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp import server
from astrophoto.mcp.discovery import Catalog


def test_visibility_and_input_safety(tmp_path, caplog, capsys):
    async def exercise():
        app = Application(RuntimeAppSettings(data_home=tmp_path), trusted_local=True, services=Probe)
        await app.start()
        rights = {"visible": True, "write": True}
        entries = operations(app, rights)
        caps = {"probe": "Test record"}
        try:
            async with Client(server.create_server(Catalog(caps, entries))) as client:
                assert "probe" in (await client.call_tool("usage_guide", {})).content[0].text
                category = (await client.call_tool("list_tool_categories", {})).structured_content["categories"][0]["name"]
                tools = (await client.call_tool("list_category_tools", {"category": category})).structured_content["tools"]
                assert [t["name"] for t in tools] == ["probe_get", "probe_set"]
                assert [t["readOnly"] for t in tools] == [True, False]
                selection = {"category": category, "names": ["probe_get", "probe_set"], "include_output": True}
                tools = (await client.call_tool("list_category_tools", selection)).structured_content["tools"]
                assert tools[1]["inputSchema"] == ProbeUpdate.model_json_schema()
                assert tools[1]["outputSchema"] == Record.model_json_schema(mode="serialization")
                payload = {"name": "probe_set", "arguments": {"value": "after", "expected_version": 1}}
                await failure(client, "probe_set", payload["arguments"], "UNKNOWN_TOOL")
                rights["visible"] = False
                rejected = await failure(client, "list_category_tools", selection, "UNKNOWN_TOOL")
                missing = {**selection, "names": ["probe_get", "private-value"]}
                assert rejected == await failure(client, "list_category_tools", missing, "UNKNOWN_TOOL")
                hidden = await failure(client, "call_tool", payload, "UNKNOWN_TOOL")
                unknown = await failure(client, "call_tool", {"name": "private-value"}, "UNKNOWN_TOOL")
                assert hidden == unknown
                assert "probe_set" not in str((await client.call_tool("list_category_tools", {"category": category})).structured_content)
                rights.update(visible=True, write=False)
                await failure(client, "call_tool", payload, "UNAUTHORIZED_STORAGE_OPERATION")
                rights["write"] = True
                for data in (
                    {"name": "probe_set", "arguments": None},
                    {"name": "probe_set", "arguments": {"value": "private-value", "expected_version": True}},
                    {"name": "probe_get", "private-value": 1},
                    {"name": "probe_get", "arguments": {"private-value": 1}},
                ):
                    await failure(client, "call_tool", data, "INVALID_REQUEST")
                assert (await client.call_tool("call_tool", {"name": "probe_get"})).structured_content == {
                    "value": "before",
                    "row_version": 1,
                }
                result = await client.call_tool("call_tool", payload)
                assert result.structured_content == json.loads(result.content[0].text) == {"value": "after", "row_version": 2}
                await failure(client, "call_tool", payload, "REVISION_CONFLICT")
        finally:
            await app.close()

    caplog.set_level(logging.INFO)
    asyncio.run(exercise())
    assert "private-value" not in caplog.text + capsys.readouterr().err
    logs = list((tmp_path / "logs").glob("*.jsonl"))
    content = logs[0].read_text(encoding="utf-8")
    assert "private-value" not in content
    assert any(
        row["event_name"] == "mcp.tool_failed" and row["attributes"].get("request_id") for row in map(json.loads, content.splitlines())
    )


def test_discovery_tracks_visibility_without_open_storage(tmp_path):
    async def exercise():
        (tmp_path / "foreign").touch()
        app = Application(RuntimeAppSettings(data_home=tmp_path), trusted_local=True, services=Probe)
        rights = {"visible": True, "write": True}
        catalog = Catalog({"probe": "Test record"}, operations(app, rights)[1:])
        await app.start()
        try:
            assert app.storage.library_lifecycle_status == "unavailable"
            async with Client(server.create_server(catalog)) as client:
                assert "probe" in (await client.call_tool("usage_guide", {})).content[0].text
                payload = {"name": "probe_set", "arguments": {"value": "after", "expected_version": 1}}
                await failure(client, "call_tool", payload, "STORAGE_NOT_OPEN")
                rights["visible"] = False
                assert "probe" not in (await client.call_tool("usage_guide", {})).content[0].text
                assert (await client.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
                await failure(client, "list_category_tools", {"category": "probe"}, "UNKNOWN_CATEGORY")
                await failure(client, "call_tool", payload, "UNKNOWN_TOOL")
        finally:
            await app.close()

    asyncio.run(exercise())


def test_only_selected_domain_is_disclosed():
    calls = []

    def execute(_):
        calls.append(1)
        return Record(value="called", row_version=1)

    async def exercise():
        categories = {f"domain_{i}": f"Group {i}" for i in range(10)}
        entries = [sample_operation(f"{group}_action_{j}", group, execute=execute) for group in categories for j in range(20)]
        async with Client(server.create_server(Catalog(categories, entries))) as client:
            listed = await client.list_tools()
            assert len(listed) == 4
            for tool in listed:
                assert tool.annotations.read_only_hint == (tool.name != "call_tool")
                assert tool.annotations.open_world_hint is False
            describe = next(tool for tool in listed if tool.name == "list_category_tools")
            assert set(describe.input_schema["properties"]) == {"category", "names", "include_output"}
            assert describe.input_schema["required"] == ["category"]
            assert {t.name for t in listed} == {"usage_guide", "list_tool_categories", "list_category_tools", "call_tool"}
            assert "_action_" not in str(listed)
            guide = await client.call_tool("usage_guide", {})
            assert "_action_" not in str(guide.content)
            result = await client.call_tool("list_tool_categories", {})
            assert result.structured_content == {"categories": [{"name": k, "description": v} for k, v in categories.items()]}
            assert "_action_" not in str(result.content)
            details = (await client.call_tool("list_category_tools", {"category": "domain_2"})).structured_content
            assert [t["name"] for t in details["tools"]] == [f"domain_2_action_{j}" for j in range(20)]
            assert "domain_3_action_" not in str(details)
            assert all(set(item) == {"name", "description", "readOnly"} for item in details["tools"])
            base = {"category": "domain_2"}
            names = ["domain_2_action_9", "domain_2_action_1"]
            for invalid in (
                {"names": []},
                {"names": [" "]},
                {"names": [1]},
                {"names": names * 2},
                {"include_output": True},
                {"include_output": "false"},
                {"names": None, "include_output": True},
            ):
                await failure(client, "list_category_tools", base | invalid, "INVALID_REQUEST")
            await failure(client, "list_category_tools", base | {"names": [*names, "domain_3_action_1"]}, "UNKNOWN_TOOL")
            selected = await client.call_tool("list_category_tools", base | {"names": names})
            inputs = selected.structured_content["tools"]
            assert [item["name"] for item in inputs] == names
            assert all("inputSchema" in item and "outputSchema" not in item for item in inputs)
            one = await client.call_tool("list_category_tools", base | {"names": names[:1]})
            assert one.structured_content["tools"] == inputs[:1]
            await failure(client, "domain_2_action_0", {}, "UNKNOWN_TOOL")
            assert not calls
            result = await client.call_tool("call_tool", {"name": "domain_2_action_0"})
            assert result.structured_content["value"] == "called"
            assert calls == [1]

    asyncio.run(exercise())
