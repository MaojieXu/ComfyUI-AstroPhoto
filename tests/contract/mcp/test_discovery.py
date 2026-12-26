"""Contract checks for MCP progressive discovery, visibility and input safety."""

import asyncio
import json
import logging

from fastmcp import Client
from tests.support.mcp import build_sample_operation, verify_tool_failure_response
from tests.support.probe import IsolatedProbeService, ProbeRecordOutput, ProbeUpdateInput
from tests.support.probe_adapters import build_probe_operations

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp import server
from astrophoto.mcp.discovery import PublicOperationCatalog


def test_visibility_and_input_safety(tmp_path, caplog, capsys):
    async def verify_visibility_and_input_safety():
        """Verify public discovery, permissions, input errors and log sanitization."""
        application_runtime_owner = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
            library_services_factory=IsolatedProbeService,
        )
        await application_runtime_owner.start_application_lifecycle()
        runtime_permission_state = {"visible": True, "write": True}
        declared_operation_definitions = build_probe_operations(
            application_runtime_owner,
            runtime_permission_state,
        )
        category_description_map = {"probe": "Test record"}
        try:
            async with Client(
                server.create_mcp_server(
                    PublicOperationCatalog(
                        category_description_map,
                        declared_operation_definitions,
                    )
                )
            ) as mcp_protocol_client:
                assert "probe" in (await mcp_protocol_client.call_tool("usage_guide", {})).content[0].text
                selected_category_name = (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content["categories"][
                    0
                ]["name"]
                category_tool_descriptions = (
                    await mcp_protocol_client.call_tool(
                        "list_category_tools",
                        {"category": selected_category_name},
                    )
                ).structured_content["tools"]
                assert [tool_description_record["name"] for tool_description_record in category_tool_descriptions] == [
                    "probe_get",
                    "probe_set",
                ]
                assert [tool_description_record["readOnly"] for tool_description_record in category_tool_descriptions] == [True, False]
                selected_tool_request = {
                    "category": selected_category_name,
                    "names": ["probe_get", "probe_set"],
                    "include_output": True,
                }
                category_tool_descriptions = (
                    await mcp_protocol_client.call_tool(
                        "list_category_tools",
                        selected_tool_request,
                    )
                ).structured_content["tools"]
                assert category_tool_descriptions[1]["inputSchema"] == ProbeUpdateInput.model_json_schema()
                assert category_tool_descriptions[1]["outputSchema"] == ProbeRecordOutput.model_json_schema(mode="serialization")
                probe_set_tool_request = {
                    "name": "probe_set",
                    "arguments": {"value": "after", "expected_version": 1},
                }
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "probe_set",
                    probe_set_tool_request["arguments"],
                    "UNKNOWN_TOOL",
                )
                runtime_permission_state["visible"] = False
                rejected_request_error = await verify_tool_failure_response(
                    mcp_protocol_client,
                    "list_category_tools",
                    selected_tool_request,
                    "UNKNOWN_TOOL",
                )
                missing_tool_request = {
                    **selected_tool_request,
                    "names": ["probe_get", "private-value"],
                }
                assert rejected_request_error == await verify_tool_failure_response(
                    mcp_protocol_client,
                    "list_category_tools",
                    missing_tool_request,
                    "UNKNOWN_TOOL",
                )
                hidden_tool_error = await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    probe_set_tool_request,
                    "UNKNOWN_TOOL",
                )
                unknown_tool_error = await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    {"name": "private-value"},
                    "UNKNOWN_TOOL",
                )
                assert hidden_tool_error == unknown_tool_error
                assert "probe_set" not in str(
                    (
                        await mcp_protocol_client.call_tool(
                            "list_category_tools",
                            {"category": selected_category_name},
                        )
                    ).structured_content
                )
                runtime_permission_state.update(visible=True, write=False)
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    probe_set_tool_request,
                    "UNAUTHORIZED_STORAGE_OPERATION",
                )
                runtime_permission_state["write"] = True
                for invalid_tool_call_request in (
                    {"name": ["private-value"]},
                    {"name": "probe_set", "arguments": None},
                    {"name": "probe_set", "arguments": {"value": "private-value", "expected_version": True}},
                    {"name": "probe_get", "private-value": 1},
                    {"name": "probe_get", "arguments": {"private-value": 1}},
                ):
                    await verify_tool_failure_response(
                        mcp_protocol_client,
                        "call_tool",
                        invalid_tool_call_request,
                        "INVALID_REQUEST",
                    )
                assert (
                    await mcp_protocol_client.call_tool(
                        "call_tool",
                        {"name": "probe_get"},
                    )
                ).structured_content == {
                    "value": "before",
                    "row_version": 1,
                }
                probe_set_tool_result = await mcp_protocol_client.call_tool(
                    "call_tool",
                    probe_set_tool_request,
                )
                assert (
                    probe_set_tool_result.structured_content
                    == json.loads(probe_set_tool_result.content[0].text)
                    == {"value": "after", "row_version": 2}
                )
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    probe_set_tool_request,
                    "REVISION_CONFLICT",
                )
        finally:
            await application_runtime_owner.close_application_lifecycle()

    caplog.set_level(logging.INFO)
    asyncio.run(verify_visibility_and_input_safety())
    assert "private-value" not in caplog.text + capsys.readouterr().err
    runtime_log_files = list((tmp_path / "logs").glob("*.jsonl"))
    runtime_log_text = runtime_log_files[0].read_text(encoding="utf-8")
    assert "private-value" not in runtime_log_text
    assert any(
        logged_event_record["event_name"] == "mcp.tool_failed" and logged_event_record["attributes"].get("request_id")
        for logged_event_record in map(json.loads, runtime_log_text.splitlines())
    )


def test_discovery_tracks_visibility_without_open_storage(tmp_path):
    async def verify_visibility_without_storage():
        """Verify discovery reflects visibility without requiring open storage."""
        (tmp_path / "foreign").touch()
        application_runtime_owner = AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
            library_services_factory=IsolatedProbeService,
        )
        runtime_permission_state = {"visible": True, "write": True}
        public_operation_catalog = PublicOperationCatalog(
            {"probe": "Test record"},
            build_probe_operations(application_runtime_owner, runtime_permission_state)[1:],
        )
        await application_runtime_owner.start_application_lifecycle()
        try:
            assert application_runtime_owner.library_storage_manager.library_lifecycle_status == "unavailable"
            async with Client(server.create_mcp_server(public_operation_catalog)) as mcp_protocol_client:
                assert "probe" in (await mcp_protocol_client.call_tool("usage_guide", {})).content[0].text
                probe_set_tool_request = {
                    "name": "probe_set",
                    "arguments": {"value": "after", "expected_version": 1},
                }
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    probe_set_tool_request,
                    "STORAGE_NOT_OPEN",
                )
                runtime_permission_state["visible"] = False
                assert "probe" not in (await mcp_protocol_client.call_tool("usage_guide", {})).content[0].text
                assert (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "list_category_tools",
                    {"category": "probe"},
                    "UNKNOWN_CATEGORY",
                )
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "call_tool",
                    probe_set_tool_request,
                    "UNKNOWN_TOOL",
                )
        finally:
            await application_runtime_owner.close_application_lifecycle()

    asyncio.run(verify_visibility_without_storage())


def test_only_selected_domain_is_disclosed():
    execution_call_records = []

    def dispatch_synthetic_operation(_):
        """Record one synthetic operation execution and return a public record.

        Args:
            _: Validated operation input ignored by the synthetic action.

        Returns:
            Public record produced by the synthetic operation.
        """
        execution_call_records.append(1)
        return ProbeRecordOutput(value="called", row_version=1)

    async def verify_selected_domain_disclosure():
        """Verify only the four entrypoints and selected category are disclosed."""
        category_descriptions_by_name = {
            f"domain_{synthetic_domain_index}": f"Group {synthetic_domain_index}" for synthetic_domain_index in range(10)
        }
        synthetic_operation_definitions = [
            build_sample_operation(
                f"{domain_group_name}_action_{synthetic_action_index}",
                domain_group_name,
                operation_execution_callback=dispatch_synthetic_operation,
            )
            for domain_group_name in category_descriptions_by_name
            for synthetic_action_index in range(20)
        ]
        async with Client(
            server.create_mcp_server(
                PublicOperationCatalog(
                    category_descriptions_by_name,
                    synthetic_operation_definitions,
                )
            )
        ) as mcp_protocol_client:
            listed_public_tools = await mcp_protocol_client.list_tools()
            assert len(listed_public_tools) == 4
            for listed_public_tool in listed_public_tools:
                assert listed_public_tool.annotations.read_only_hint == (listed_public_tool.name != "call_tool")
                assert listed_public_tool.annotations.open_world_hint is False
            category_describe_tool = next(
                listed_public_tool for listed_public_tool in listed_public_tools if listed_public_tool.name == "list_category_tools"
            )
            assert set(category_describe_tool.input_schema["properties"]) == {
                "category",
                "names",
                "include_output",
            }
            assert category_describe_tool.input_schema["required"] == ["category"]
            assert {listed_public_tool.name for listed_public_tool in listed_public_tools} == {
                "usage_guide",
                "list_tool_categories",
                "list_category_tools",
                "call_tool",
            }
            assert "_action_" not in str(listed_public_tools)
            usage_guide_payload = await mcp_protocol_client.call_tool(
                "usage_guide",
                {},
            )
            assert "_action_" not in str(usage_guide_payload.content)
            category_result_payload = await mcp_protocol_client.call_tool(
                "list_tool_categories",
                {},
            )
            assert category_result_payload.structured_content == {
                "categories": [
                    {
                        "name": public_category_name,
                        "description": category_description_text,
                    }
                    for public_category_name, category_description_text in category_descriptions_by_name.items()
                ]
            }
            assert "_action_" not in str(category_result_payload.content)
            category_details_payload = (
                await mcp_protocol_client.call_tool(
                    "list_category_tools",
                    {"category": "domain_2"},
                )
            ).structured_content
            assert [tool_summary_record["name"] for tool_summary_record in category_details_payload["tools"]] == [
                f"domain_2_action_{synthetic_action_index}" for synthetic_action_index in range(20)
            ]
            assert "domain_3_action_" not in str(category_details_payload)
            assert all(
                set(tool_summary_record) == {"name", "description", "readOnly"} for tool_summary_record in category_details_payload["tools"]
            )
            base_category_request = {"category": "domain_2"}
            requested_operation_names = ["domain_2_action_9", "domain_2_action_1"]
            for invalid_tool_request in (
                {"names": []},
                {"names": [" "]},
                {"names": [1]},
                {"names": requested_operation_names * 2},
                {"include_output": True},
                {"include_output": "false"},
                {"names": None, "include_output": True},
            ):
                await verify_tool_failure_response(
                    mcp_protocol_client,
                    "list_category_tools",
                    base_category_request | invalid_tool_request,
                    "INVALID_REQUEST",
                )
            await verify_tool_failure_response(
                mcp_protocol_client,
                "list_category_tools",
                base_category_request | {"names": [*requested_operation_names, "domain_3_action_1"]},
                "UNKNOWN_TOOL",
            )
            selected_tool_response = await mcp_protocol_client.call_tool(
                "list_category_tools",
                base_category_request | {"names": requested_operation_names},
            )
            selected_tool_descriptions = selected_tool_response.structured_content["tools"]
            assert [tool_description_record["name"] for tool_description_record in selected_tool_descriptions] == requested_operation_names
            assert all(
                "inputSchema" in tool_description_record and "outputSchema" not in tool_description_record
                for tool_description_record in selected_tool_descriptions
            )
            single_tool_response = await mcp_protocol_client.call_tool(
                "list_category_tools",
                base_category_request | {"names": requested_operation_names[:1]},
            )
            assert single_tool_response.structured_content["tools"] == selected_tool_descriptions[:1]
            await verify_tool_failure_response(
                mcp_protocol_client,
                "domain_2_action_0",
                {},
                "UNKNOWN_TOOL",
            )
            assert not execution_call_records
            executed_operation_payload = await mcp_protocol_client.call_tool(
                "call_tool",
                {"name": "domain_2_action_0"},
            )
            assert executed_operation_payload.structured_content["value"] == "called"
            assert execution_call_records == [1]

    asyncio.run(verify_selected_domain_disclosure())
