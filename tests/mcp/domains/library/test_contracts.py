import asyncio
import warnings

import httpx
import anyio
import pytest
from fastmcp import Client
from pydantic.json_schema import PydanticJsonSchemaWarning
from pydantic import ValidationError

from astrophoto.mcp.server import create_server
from astrophoto.mcp.tools.schemas.library import EquipmentBinding


TOOLS = {
    "library_list", "library_get", "library_list_subframes", "library_inspect_folder", "library_import",
    "library_import_status", "library_add_subframes", "library_update", "library_remove", "library_remove_subframe",
    "library_find_calibration", "library_find_import_calibration", "library_bind_calibration", "library_unbind_calibration", "library_batch_calibration", "library_deletion_impact",
    "project_list", "project_get", "project_create", "project_update", "project_delete", "project_create_folders",
    "project_add_assets", "project_update_node", "project_remove_node", "project_impact",
}


def test_filter_state_optional_but_not_nullable():
    assert EquipmentBinding().model_dump(exclude_unset=True) == {}
    assert EquipmentBinding(equipment_group=None).model_dump(exclude_unset=True) == {'equipment_group': None}
    with pytest.raises(ValidationError):
        EquipmentBinding.model_validate({'filter_state': None})


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_catalog_tool_discovery(monkeypatch, mode, business_tools):

    async def exercise():
        with warnings.catch_warnings():
            warnings.simplefilter("error", PydanticJsonSchemaWarning)
            async with Client(create_server("http://127.0.0.1:8188"), mode=mode) as client:
                tools = {tool.name: tool for tool in await business_tools(client)}
                assert TOOLS == {name for name in tools if name.startswith(("library_", "calibration_", "project_"))}
                schema = tools["library_import"].input_schema
                assert schema["properties"]["asset_type"]["enum"] == [
                    "subframe_collection", "video", "master_frame", "image_result"]
                assert "master_type" in schema["properties"]
                assert "source_collection_name" not in schema["properties"]
                assert schema["properties"]["source_paths"].get("description")
                assert tools["library_find_calibration"].input_schema["properties"]["master_type"]
                assert list(tools["library_get"].input_schema["properties"]) == ["name"]
                update = tools["library_update"].input_schema
                assert update["required"] == ["name"]
                assert {"type": "null"} in update["properties"]["notes"]["anyOf"]
                assert "source_collection_name" not in update["properties"]
                assert {"type": "null"} in update["properties"]["equipment"]["anyOf"]
                assert "null" not in str(update["properties"]["frame_type"])
                project = tools["project_update"].input_schema
                assert project["required"] == ["project_name"]
                assert {"type": "null"} in project["properties"]["notes"]["anyOf"]
                assert tools["library_get"].annotations.read_only_hint
                assert tools["project_delete"].annotations.destructive_hint
                assert "storage_delete_managed_file" not in tools
                assert tools["library_remove"].annotations.destructive_hint
                add_schema = tools["project_add_assets"].input_schema
                asset_schema = add_schema['properties']['assets']['items']
                assert set(asset_schema['properties']) == {'name', 'alias'}
                assert asset_schema['required'] == ['name']
                assert tools['project_get'].input_schema['properties']['recursive']['type'] == 'boolean'

    asyncio.run(exercise())


def test_tools_require_direct_loopback(monkeypatch, business_tools):

    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188/proxy")) as client:
            assert TOOLS.isdisjoint(tool.name for tool in await business_tools(client))

    asyncio.run(exercise())


def test_update_schemas_preserve_optional_and_nullable_fields(business_tools):
    async def exercise():
        with anyio.fail_after(30):
            async with Client(create_server('http://127.0.0.1:8188')) as client:
                tools = {tool.name: tool for tool in await business_tools(client)}
                for name, primary in [('library_update', 'name'), ('project_update', 'project_name')]:
                    schema = tools[name].input_schema
                    assert schema['required'] == [primary]
                    assert {'type': 'null'} in schema['properties']['notes']['anyOf']
                    assert 'null' not in str(schema['properties']['new_name'])
                    result = await client.call_tool(name, {primary: 'test', 'new_name': None}, raise_on_error=False)
                    assert result.is_error
    asyncio.run(exercise())


def test_catalog_schema_rejects_invalid_requests_before_http(monkeypatch):

    def handler(request):
        pytest.fail(f"Unexpected request: {request.method} {request.url.path}")

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))
        async with Client(server) as client:
            for tool, args in [
                ("library_list", {"limit": 0}),
                ("library_list", {"limit": 101}),
                ("library_list", {"cursor": "invalid"}),
                ("library_get", {"asset": {"name": "M31", "asset_type": "light"}}),
                ("library_import", {"asset_type": "video", "name": "Jupiter", "source_paths": []}),
                ("project_create_folders", {"project_name": "M31", "paths": ["relative"]}),
                ("library_get", {"asset": {"name": "M31", "asset_type": "video", "extra": True}}),
            ]:
                assert (await client.call_tool(tool, args, raise_on_error=False)).is_error, (tool, args)

    asyncio.run(exercise())


MIGRATED_CALLS = [
    ("library_list", {}),
    ("library_get", {"name": "Asset"}),
    ("library_update", {"name": "Asset", "notes": "note"}),
    ("library_deletion_impact", {"name": "Asset"}),
    ("library_remove", {"name": "Asset", "confirmation": "handle", "confirmed": True}),
    ("library_remove_subframe", {"collection_name": "Asset", "file_name": "a.fit",
                                 "confirmation": "handle", "confirmed": True}),
    ("library_list_subframes", {"collection_name": "Asset"}),
    ("library_inspect_folder", {"folder_path": "/data"}),
    ("library_find_calibration", {"collection_name": "Asset"}),
    ("library_find_import_calibration", {"frame_type": "light"}),
    ("library_bind_calibration", {"collection_name": "Asset", "master_names": ["Dark"]}),
    ("library_unbind_calibration", {"collection_name": "Asset", "master_name": "Dark"}),
    ("library_batch_calibration", {"collection_names": ["Asset"], "master_name": "Dark", "action": "bind"}),
    ("library_import", {"asset_type": "video", "name": "Asset", "source_paths": ["/data/clip.mp4"]}),
    ("library_add_subframes", {"collection_name": "Asset", "source_paths": ["/data/lights"]}),
    ("library_import_status", {"task": "v1.12345678-1234-4123-8123-123456789abc.87654321-1234-4123-8123-123456789abc"}),
]


def test_unbound_library_tools_refuse_without_http():
    requests = []

    def deny(request):
        requests.append(str(request.url))
        return httpx.Response(500, json={"error": {"code": "UNEXPECTED_HTTP"}})

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(deny),
                               services=None)
        async with Client(server) as client:
            for tool, args in MIGRATED_CALLS:
                result = await client.call_tool(tool, args, raise_on_error=False)
                assert result.is_error and "HOST_NOT_BOUND" in result.content[0].text
    asyncio.run(exercise())
    assert requests == []
