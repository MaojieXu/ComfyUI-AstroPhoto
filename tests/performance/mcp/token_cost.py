"""Measure model-facing JSON on isolated Streamable HTTP calls. Persist counts only."""

import asyncio
import json
import sys
from collections.abc import Callable
from contextlib import asynccontextmanager
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import Any

from fastmcp import Client
from tests.performance.support.protocol import open_mcp_application
from tests.performance.support.reporting import git_identity
from tests.performance.support.sources import create_fits_sources
from tests.support.temp_roots import open_isolated_appdata_root

from astrophoto.schemas.workflow import WorkflowReplyDocument
from astrophoto.services.workflow import WorkflowClientRouterService


def _build_benchmark_workflow_browser() -> WorkflowClientRouterService:
    """Use the production bridge with a deterministic browser reply fixture."""
    benchmark_canvas_field_map = {
        "canvas_id": 1797753600001,
        "name": "Benchmark",
        "active": True,
        "saved": False,
        "modified": False,
        "node_count": 0,
        "version": 1,
    }

    def receive_browser_workflow_reply(
        browser_event_name: str,
        bridge_message_payload: dict[str, object],
        browser_client_identifier: str,
    ) -> None:
        """Relay one simulated browser response to the workflow bridge.

        Args:
            browser_event_name: Workflow event name supplied by the router.
            bridge_message_payload: Request envelope emitted by the workflow bridge.
            browser_client_identifier: Browser connection identifier receiving the event.
        """
        workflow_operation_name = bridge_message_payload["operation"]
        workflow_operation_arguments = bridge_message_payload["arguments"]
        assert isinstance(workflow_operation_arguments, dict)
        browser_reply_payload_map: dict[str, object]
        if workflow_operation_name == "create_workflow":
            browser_reply_payload_map = dict(benchmark_canvas_field_map)
        else:
            assert workflow_operation_arguments["canvas_id"] == benchmark_canvas_field_map["canvas_id"]
            probe_node_field_map: dict[str, object] = {
                "id": 1,
                "type": "AstroPhotoProbeSource",
                "pos": [100, 200],
            }
            if workflow_operation_name == "update_node":
                assert workflow_operation_arguments["node_id"] == probe_node_field_map["id"]
                probe_node_field_map["title"] = workflow_operation_arguments["title"]
            browser_reply_payload_map = {
                "canvas_id": benchmark_canvas_field_map["canvas_id"],
                "version": 2,
                "node_id": probe_node_field_map["id"],
                "node": probe_node_field_map,
            }
        workflow_router_service.receive_workflow_reply(
            WorkflowReplyDocument.model_validate(
                {
                    "request_id": bridge_message_payload["request_id"],
                    "client_id": browser_client_identifier,
                    "result": {"ok": True, "data": browser_reply_payload_map},
                }
            )
        )

    workflow_router_service = WorkflowClientRouterService(
        receive_browser_workflow_reply,
        lambda workflow_session_identifier: workflow_session_identifier == "benchmark",
    )
    workflow_router_service.register_workflow_client("benchmark")
    return workflow_router_service


def _calculate_token_totals(token_row_entries: list[dict[str, Any]]) -> dict[str, int]:
    """Calculate aggregate token counts for one group of exchange rows.

    Args:
        token_row_entries: Measured request and response token row mappings.

    Returns:
        Aggregate call, request token and response token counts.
    """
    return {
        "calls": len(token_row_entries),
        "request": sum(token_row_entry["request"] for token_row_entry in token_row_entries),
        "response": sum(token_row_entry["response"] for token_row_entry in token_row_entries),
    }


@asynccontextmanager
async def _retain_opened_mcp_client(mcp_protocol_client):
    """Yield an already opened MCP client without changing its lifetime.

    Args:
        mcp_protocol_client: Client opened by the outer benchmark context.

    Yields:
        The same MCP client for the nested benchmark body.
    """
    yield mcp_protocol_client


async def _measure_token_trial(
    temporary_root_path: Path,
    token_encoder_callback: Callable[[str], list[int]],
) -> dict[str, object]:
    """Record one isolated Streamable HTTP tool exchange for token accounting.

    Args:
        temporary_root_path: Test-owned directory for the isolated application.
        token_encoder_callback: Callback encoding compact JSON text into token identifiers.

    Returns:
        Per-trial token totals, grouped totals, protocol versions and exchange rows.
    """
    token_row_entries: list[dict[str, Any]] = []

    def calculate_json_token_cost(encoded_payload_value: object) -> int:
        """Count tokens in one compact JSON-serialized tool payload.

        Args:
            encoded_payload_value: JSON-compatible payload value to serialize and encode.

        Returns:
            Token count returned by the configured tokenizer codec.
        """
        serialized_json_text = json.dumps(
            encoded_payload_value,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        return len(token_encoder_callback(serialized_json_text))

    async with open_mcp_application(
        temporary_root_path / "data",
        workflow_browser_service=_build_benchmark_workflow_browser(),
    ) as (
        running_application_instance,
        mcp_protocol_client,
        listener_endpoint_url,
    ):
        assert running_application_instance.library_storage_manager.library_lifecycle_status == "ready"
        async with _retain_opened_mcp_client(mcp_protocol_client) as mcp_protocol_client:

            async def invoke_token_recorded_tool(
                operation_group_name: str,
                protocol_operation_name: str,
                /,
                *,
                mcp_connection_client: Client[Any] = mcp_protocol_client,
                should_expect_expired_reference: bool = False,
                **operation_call_arguments: object,
            ) -> dict[str, Any]:
                """Invoke one public MCP operation and append its token-cost row.

                Args:
                    operation_group_name: Logical workload group used for aggregation.
                    protocol_operation_name: Business operation or public entry name.
                    mcp_connection_client: Streamable HTTP MCP client used for the call.
                    should_expect_expired_reference: Whether an expired short reference is expected.
                    **operation_call_arguments: Business arguments forwarded to the operation.

                Returns:
                    Structured response mapping, or an empty mapping for text-only entries.
                """
                is_discovery_group = operation_group_name == "discovery"
                public_tool_name = protocol_operation_name if is_discovery_group else "call_tool"
                public_tool_parameters = (
                    operation_call_arguments
                    if is_discovery_group
                    else {"name": protocol_operation_name, "arguments": operation_call_arguments}
                )
                mcp_tool_result = await mcp_connection_client.call_tool(
                    public_tool_name,
                    public_tool_parameters,
                    raise_on_error=not should_expect_expired_reference,
                )
                result_payload_value: dict[str, Any] | str | None = mcp_tool_result.structured_content
                if result_payload_value is None:
                    text_content_item = mcp_tool_result.content[0]
                    assert text_content_item.type == "text"
                    result_payload_value = text_content_item.text
                if should_expect_expired_reference:
                    assert mcp_tool_result.is_error
                    parsed_error_payload = (
                        result_payload_value if isinstance(result_payload_value, dict) else json.loads(result_payload_value)
                    )
                    assert parsed_error_payload["error"]["details"]["validation_type"] == "invalid_reference"
                if operation_group_name == "workflow":
                    assert isinstance(result_payload_value, dict)
                    assert result_payload_value["ok"], result_payload_value["error"]
                token_row_entries.append(
                    {
                        "group": operation_group_name,
                        "operation": protocol_operation_name,
                        "category": operation_call_arguments.get("category"),
                        "error": mcp_tool_result.is_error,
                        "request": calculate_json_token_cost({"name": public_tool_name, "arguments": public_tool_parameters}),
                        "response": (
                            calculate_json_token_cost(result_payload_value)
                            if isinstance(result_payload_value, dict)
                            else len(token_encoder_callback(result_payload_value))
                        ),
                    }
                )
                if isinstance(result_payload_value, dict):
                    return result_payload_value
                assert protocol_operation_name == "usage_guide" or should_expect_expired_reference
                return {}

            await invoke_token_recorded_tool("discovery", "usage_guide")
            category_listing_payload = await invoke_token_recorded_tool(
                "discovery",
                "list_tool_categories",
            )
            operation_names_by_category = {
                "workflow": ["create_workflow", "add_node", "update_node"],
                "equipment": [
                    "equipment_create",
                    "equipment_list",
                    "equipment_deletion_impact",
                    "equipment_delete",
                ],
                "assets": [
                    "asset_import_preview",
                    "asset_import_commit",
                    "asset_operation_get",
                    "asset_operation_lookup",
                    "asset_operation_list",
                    "asset_search",
                ],
            }
            discovered_counts_by_category = {}
            summary_rows_by_category = {}
            asset_tool_names = []
            for category_summary_entry in category_listing_payload["categories"]:
                category_key_name = category_summary_entry["name"]
                category_tool_payload = await invoke_token_recorded_tool(
                    "discovery",
                    "list_category_tools",
                    category=category_key_name,
                )
                category_tool_entries = category_tool_payload["tools"]
                assert category_tool_entries and all(
                    set(category_tool_entry) == {"name", "description", "readOnly"} for category_tool_entry in category_tool_entries
                )
                summary_rows_by_category[category_key_name] = token_row_entries[-1]
                if category_key_name == "assets":
                    asset_tool_names = [category_tool_entry["name"] for category_tool_entry in category_tool_entries]
                discovered_counts_by_category[category_key_name] = len(category_tool_entries)
                if category_key_name in operation_names_by_category:
                    requested_operation_names = operation_names_by_category[category_key_name]
                    selected_tool_payload = await invoke_token_recorded_tool(
                        "discovery",
                        "list_category_tools",
                        category=category_key_name,
                        names=requested_operation_names,
                    )
                    assert [
                        selected_tool_entry["name"] for selected_tool_entry in selected_tool_payload["tools"]
                    ] == requested_operation_names
                    assert all(
                        "inputSchema" in selected_tool_entry and "outputSchema" not in selected_tool_entry
                        for selected_tool_entry in selected_tool_payload["tools"]
                    )

            # Independent probes do not contribute to the combined business workload.
            asset_summary_row = summary_rows_by_category["assets"]
            full_definition_result = await mcp_protocol_client.call_tool(
                "list_category_tools",
                {
                    "category": "assets",
                    "names": asset_tool_names,
                    "include_output": True,
                },
            )
            full_definition_payload = full_definition_result.structured_content
            assert full_definition_payload is not None
            assert [category_tool_entry["name"] for category_tool_entry in full_definition_payload["tools"]] == asset_tool_names
            assert all("outputSchema" in category_tool_entry for category_tool_entry in full_definition_payload["tools"])
            # The former API returned all definitions for the category-only request.
            token_cost_scenarios_by_name = {
                "legacy_projection": _calculate_token_totals(
                    [
                        {
                            "request": asset_summary_row["request"],
                            "response": calculate_json_token_cost(full_definition_payload),
                        }
                    ]
                ),
                "summary": _calculate_token_totals([asset_summary_row]),
            }
            for token_task_name, task_operation_names in {
                "search": ["asset_search"],
                "import": [
                    "asset_import_preview",
                    "asset_import_commit",
                    "asset_operation_get",
                ],
            }.items():
                task_arguments_map = {"category": "assets", "names": task_operation_names}
                task_definition_result = await mcp_protocol_client.call_tool(
                    "list_category_tools",
                    task_arguments_map,
                )
                task_result_payload = task_definition_result.structured_content
                assert task_result_payload is not None
                assert [category_tool_entry["name"] for category_tool_entry in task_result_payload["tools"]] == task_operation_names
                assert all(
                    "inputSchema" in category_tool_entry and "outputSchema" not in category_tool_entry
                    for category_tool_entry in task_result_payload["tools"]
                )
                definition_detail_map = {
                    "request": calculate_json_token_cost(
                        {
                            "name": "list_category_tools",
                            "arguments": task_arguments_map,
                        }
                    ),
                    "response": calculate_json_token_cost(task_result_payload),
                }
                token_cost_scenarios_by_name[token_task_name] = _calculate_token_totals([asset_summary_row, definition_detail_map])
                token_cost_scenarios_by_name[token_task_name + "_known_names"] = _calculate_token_totals([definition_detail_map])

            workflow_tab_payload = await invoke_token_recorded_tool(
                "workflow",
                "create_workflow",
                name="Benchmark",
            )
            workflow_canvas_identifier = workflow_tab_payload["data"]["canvas_id"]
            added_node_payload = await invoke_token_recorded_tool(
                "workflow",
                "add_node",
                canvas_id=workflow_canvas_identifier,
                expected_version=workflow_tab_payload["data"]["version"],
                type="AstroPhotoProbeSource",
                position=[100, 200],
            )
            added_node_identifier = added_node_payload["data"]["node_id"]
            updated_node_payload = await invoke_token_recorded_tool(
                "workflow",
                "update_node",
                canvas_id=workflow_canvas_identifier,
                expected_version=added_node_payload["data"]["version"],
                node_id=added_node_identifier,
                title="Test",
            )
            assert updated_node_payload["data"]["node"]["title"] == "Test"

            for equipment_profile_index in range(2):
                await invoke_token_recorded_tool(
                    "equipment",
                    "equipment_create",
                    name=f"Camera {equipment_profile_index}",
                    product_name="ASI",
                    equipment_type="camera",
                )
            first_equipment_page = await invoke_token_recorded_tool(
                "equipment",
                "equipment_list",
                limit=1,
            )
            second_equipment_page = await invoke_token_recorded_tool(
                "equipment",
                "equipment_list",
                limit=1,
                after=first_equipment_page["next_cursor"],
            )
            selected_equipment_identifier = second_equipment_page["items"][0]["id"]
            assert selected_equipment_identifier != first_equipment_page["items"][0]["id"]
            equipment_deletion_impact = await invoke_token_recorded_tool(
                "delete",
                "equipment_deletion_impact",
                id=selected_equipment_identifier,
            )
            deleted_equipment_payload = await invoke_token_recorded_tool(
                "delete",
                "equipment_delete",
                id=selected_equipment_identifier,
                expected_version=equipment_deletion_impact["row_version"],
                confirmation=equipment_deletion_impact["confirmation"],
            )
            assert deleted_equipment_payload["id"] == selected_equipment_identifier

            generated_fits_sources = create_fits_sources(
                temporary_root_path / "images",
                1,
            )
            source_file_path = generated_fits_sources[0]
            import_plan_payload = await invoke_token_recorded_tool(
                "assets",
                "asset_import_preview",
                media_type="image",
                paths=[str(source_file_path)],
            )
            assert import_plan_payload["state"] == "ready"
            accepted_import_payload = await invoke_token_recorded_tool(
                "assets",
                "asset_import_commit",
                preview_id=import_plan_payload["preview_id"],
            )
            recovered_lookup_payload = await invoke_token_recorded_tool(
                "recovery",
                "asset_operation_lookup",
                preview_id=import_plan_payload["preview_id"],
            )
            assert recovered_lookup_payload["operation_id"] == accepted_import_payload["operation_id"]
            async with asyncio.timeout(30):
                while True:
                    operation_receipt_payload = await invoke_token_recorded_tool(
                        "assets",
                        "asset_operation_get",
                        operation_id=recovered_lookup_payload["operation_id"],
                    )
                    if operation_receipt_payload["status"] not in {"queued", "running"}:
                        break
                    await asyncio.sleep(0.05)
            assert operation_receipt_payload["status"] == "completed" and operation_receipt_payload["created_count"] == 1
            asset_search_payload = await invoke_token_recorded_tool(
                "assets",
                "asset_search",
                limit=1,
            )
            assert asset_search_payload["total"] == 1
            active_protocol_version = mcp_protocol_client.protocol_version
            async with Client(listener_endpoint_url, mode="legacy") as fresh_mcp_client:
                await invoke_token_recorded_tool(
                    "session_change",
                    "asset_operation_lookup",
                    mcp_connection_client=fresh_mcp_client,
                    should_expect_expired_reference=True,
                    preview_id=import_plan_payload["preview_id"],
                )
                operation_history_payload = await invoke_token_recorded_tool(
                    "session_change",
                    "asset_operation_list",
                    mcp_connection_client=fresh_mcp_client,
                    kind="import",
                )
                assert [operation_history_entry["operation_id"] for operation_history_entry in operation_history_payload["items"]] == [
                    recovered_lookup_payload["operation_id"]
                ]
                checked_operation_payload = await invoke_token_recorded_tool(
                    "session_change",
                    "asset_operation_get",
                    mcp_connection_client=fresh_mcp_client,
                    operation_id=recovered_lookup_payload["operation_id"],
                )
                assert checked_operation_payload["status"] == "completed"
                recovery_protocol_version = fresh_mcp_client.protocol_version
    operation_group_names = sorted({token_row_entry["group"] for token_row_entry in token_row_entries})
    group_token_totals_by_name = {
        operation_group_name: _calculate_token_totals(
            [group_row_entry for group_row_entry in token_row_entries if group_row_entry["group"] == operation_group_name]
        )
        for operation_group_name in operation_group_names
    }
    return {
        "protocol": active_protocol_version,
        "assets_discovery": token_cost_scenarios_by_name,
        "recovery_protocol": recovery_protocol_version,
        "discovered": discovered_counts_by_category,
        "totals": _calculate_token_totals(token_row_entries),
        "groups": group_token_totals_by_name,
        "rows": token_row_entries,
    }


def measure_token_workflow(
    measurement_run_count: int,
    token_encoding_name: str,
    tokenizer_package_path: Path | None,
) -> dict[str, Any]:
    """Measure protocol request and response token costs across isolated trials.

    Args:
        measurement_run_count: Number of fresh isolated measurement trials.
        token_encoding_name: Tiktoken encoding name used to count model tokens.
        tokenizer_package_path: Optional compatible site-packages path containing tiktoken.

    Returns:
        Token count report with per-trial rows, aggregate groups and environment metadata.
    """
    if tokenizer_package_path:
        sys.path.append(str(tokenizer_package_path.resolve(strict=True)))
    try:
        tiktoken_package_module = import_module("tiktoken")
    except ImportError as tokenizer_import_error:
        raise SystemExit("Token counting needs tiktoken. Supply a compatible --tokenizer-site.") from (tokenizer_import_error)
    token_codec_object = tiktoken_package_module.get_encoding(token_encoding_name)
    token_trial_results = []
    for _measurement_trial_index in range(measurement_run_count):
        with open_isolated_appdata_root() as temporary_root_path:
            token_trial_results.append(
                asyncio.run(
                    _measure_token_trial(
                        temporary_root_path,
                        token_codec_object.encode_ordinary,
                    )
                )
            )
    return {
        "encoding": token_encoding_name,
        "tiktoken": version("tiktoken"),
        "fastmcp": version("fastmcp"),
        "transport": "streamable-http",
        "browser": "simulated",
        "git": git_identity(),
        "trials": token_trial_results,
    }
