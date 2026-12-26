"""Opt-in ComfyUI equipment verification. Writes are confined to a new isolated root."""

import argparse
import asyncio
import json
from pathlib import Path
from uuid import uuid4

import aiohttp
import httpx
from fastmcp import Client
from tests.support.equipment import (
    invoke_equipment_operation as equipment_mcp_caller,
)
from tests.support.host.environment import END_TO_END_ARTIFACT_ROOT, REPOSITORY_ROOT_PATH, prepare_isolated_host_fixture
from tests.support.host.verify_isolation import (
    LOCAL_AUTHENTICATION_HEADERS,
    build_http_endpoint_url,
    build_mcp_endpoint_url,
    build_target_headers,
    open_isolated_host,
    read_database_identity,
    resolve_port_owner_process,
    run_production_isolation_check,
)
from tests.support.postgres import open_postgres_connection


async def inspect_isolated_equipment_instance(
    http_client_session,
    mcp_protocol_client,
    isolated_host_data,
    host_verification_evidence,
):
    """Compare the isolated equipment API with its persistent state.

    Args:
        http_client_session: HTTP client connected to the isolated host.
        mcp_protocol_client: MCP client connected to the same host.
        isolated_host_data: Identity and port data of the running host.
        host_verification_evidence: Report mapping receiving checked observations.
    """
    api_base_url = build_http_endpoint_url(isolated_host_data)
    assert resolve_port_owner_process(isolated_host_data["ports"]) == isolated_host_data["pid"]
    assert (
        read_database_identity(Path(isolated_host_data["root"]), is_declared_database_formal=True)
        == isolated_host_data["instance"]
    )
    with open_postgres_connection(
        Path(isolated_host_data["root"])
    ) as administrator_postgres_connection:
        public_table_names = {
            table_name_record[0]
            for table_name_record in administrator_postgres_connection.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname='public'"
            )
        }
        assert {
            "storage_identity",
            "equipment",
            "equipment_setups",
            "equipment_setup_members",
        } <= public_table_names
        assert not administrator_postgres_connection.execute(
            "SELECT 1 FROM pg_constraint WHERE contype='f' AND NOT convalidated"
        ).fetchall()
    status_response_payload = (
        await http_client_session.get(
            api_base_url + "/status",
            headers=LOCAL_AUTHENTICATION_HEADERS,
        )
    ).raise_for_status().json()
    assert (
        status_response_payload["status"] == "ready"
        and status_response_payload["mcp"]["status"] == "running"
    )
    assert (
        status_response_payload["runtime_id"] == isolated_host_data["runtime"]
        and status_response_payload["storage"]["instance_id"]
        == isolated_host_data["instance"]
    )
    assert all(
        status_response_payload["capabilities"][capability_name_key][
            "available"
        ]
        for capability_name_key in ("equipment", "equipment_setups")
    )
    assert (
        await http_client_session.get(
            api_base_url + "/test/probe",
            headers=build_target_headers(isolated_host_data),
        )
    ).status_code == 404
    public_tool_names = sorted(
        public_tool_definition.name
        for public_tool_definition in await mcp_protocol_client.list_tools()
    )
    assert public_tool_names == [
        "call_tool",
        "list_category_tools",
        "list_tool_categories",
        "usage_guide",
    ]
    tool_category_records = (
        await mcp_protocol_client.call_tool("list_tool_categories", {})
    ).structured_content["categories"]
    assert [
        tool_category_record["name"]
        for tool_category_record in tool_category_records
    ] == ["equipment"]
    category_tool_records = (
        await mcp_protocol_client.call_tool(
            "list_category_tools",
            {"category": "equipment"},
        )
    ).structured_content["tools"]
    assert len(category_tool_records) == 14
    assert (
        await mcp_protocol_client.call_tool(
            "equipment_list",
            {},
            raise_on_error=False,
        )
    ).is_error
    operation_total_payloads = {}
    for http_route_path, equipment_operation_name in (
        ("/equipment", "list"),
        ("/equipment-setups", "setup_list"),
    ):
        equipment_page_payload = (
            await http_client_session.get(
                api_base_url + http_route_path,
                headers=build_target_headers(isolated_host_data),
            )
        ).raise_for_status().json()
        response_request_identifier = equipment_page_payload.pop("request_id")
        assert equipment_page_payload == await equipment_mcp_caller(
            mcp_protocol_client,
            equipment_operation_name,
        )
        operation_total_payloads[equipment_operation_name] = {
            "total": equipment_page_payload["total"],
            "request_id": response_request_identifier,
        }
    host_verification_evidence.update(
        status=status_response_payload["status"],
        capabilities=status_response_payload["capabilities"],
        tables=sorted(public_table_names),
        public=public_tool_names,
        operations=[
            category_tool_record["name"]
            for category_tool_record in category_tool_records
        ],
        pages=operation_total_payloads,
        loaded=isolated_host_data.get("loaded"),
    )


async def update_isolated_equipment_fixture(
    http_client_session,
    mcp_protocol_client,
    isolated_host_data,
    host_verification_evidence,
):
    """Exercise persisted equipment setup lifecycle changes on an isolated host.

    Args:
        http_client_session: HTTP client connected to the isolated host.
        mcp_protocol_client: MCP client connected to the same host.
        isolated_host_data: Identity and port data of the running host.
        host_verification_evidence: Report mapping receiving checked observations.
    """
    assert (
        Path(isolated_host_data["root"]).parent.parent == END_TO_END_ARTIFACT_ROOT
        and isolated_host_data["ports"] == [18188, 8766]
    )
    assert all(
        expected_empty_page["total"] == 0
        for expected_empty_page in host_verification_evidence["pages"].values()
    )
    api_base_url = build_http_endpoint_url(isolated_host_data)
    protocol_request_headers = build_target_headers(isolated_host_data)
    equipment_identifiers_by_name = {}
    for fixture_equipment_type, sample_profile_names in (
        ("camera", ["Main", "Backup"]),
        ("primary_optics", ["P"]),
        ("optical_accessory", ["A", "B"]),
        ("filter", ["Ha", "SII"]),
        ("other", ["X"]),
    ):
        for declared_profile_name in sample_profile_names:
            http_create_response = await http_client_session.post(
                api_base_url + "/equipment",
                headers=protocol_request_headers,
                json={
                    "name": declared_profile_name,
                    "equipment_type": fixture_equipment_type,
                    "product_name": (
                        "ASI2600"
                        if fixture_equipment_type == "camera"
                        else declared_profile_name
                    ),
                },
            )
            assert http_create_response.status_code == 201
            created_equipment_payload = http_create_response.json()
            assert (
                created_equipment_payload.pop("request_id")
                == http_create_response.headers["X-Request-ID"]
            )
            assert (
                type(created_equipment_payload["id"]) is int
                and created_equipment_payload["id"] > 0
            )
            equipment_identifiers_by_name[
                declared_profile_name
            ] = created_equipment_payload["id"]
            assert await equipment_mcp_caller(
                mcp_protocol_client,
                "get",
                id=created_equipment_payload["id"],
            ) == created_equipment_payload
    async with aiohttp.ClientSession() as aiohttp_client_session, aiohttp_client_session.ws_connect(
        f"http://127.0.0.1:{isolated_host_data['ports'][0]}/ws"
    ) as host_websocket_connection:
        created_setup_group_payload = await equipment_mcp_caller(
            mcp_protocol_client,
            "setup_create",
            name="Night",
            camera="main",
            primary_optics_id=equipment_identifiers_by_name["P"],
            optical_accessory_ids=[
                equipment_identifiers_by_name["A"],
                equipment_identifiers_by_name["B"],
            ],
            filter_ids=[
                equipment_identifiers_by_name["Ha"],
                equipment_identifiers_by_name["SII"],
            ],
            other_ids=[equipment_identifiers_by_name["X"]],
        )
        async with asyncio.timeout(10):
            while True:
                websocket_event_payload = (
                    await host_websocket_connection.receive_json()
                )
                if (
                    websocket_event_payload["type"]
                    == "astrophoto.resources.changed"
                ):
                    assert websocket_event_payload["data"] == {
                        "runtime_id": isolated_host_data["runtime"],
                        "instance_id": isolated_host_data["instance"],
                        "scope": "equipment",
                    }
                    host_verification_evidence["event"] = websocket_event_payload
                    break
    setup_resource_path = (
        api_base_url + "/equipment-setups/" + str(created_setup_group_payload["id"])
    )
    updated_setup_payload = (
        (
            await http_client_session.patch(
                setup_resource_path,
                headers=protocol_request_headers,
                json={
                    "expected_version": 1,
                    "optical_accessory_ids": [
                        equipment_identifiers_by_name["B"],
                        equipment_identifiers_by_name["A"],
                    ],
                },
            )
        )
        .raise_for_status()
        .json()
    )
    host_verification_evidence["edit_request"] = updated_setup_payload.pop(
        "request_id"
    )
    assert (
        updated_setup_payload["summary"]["accessories"] == ["B", "A"]
        and updated_setup_payload["row_version"] == 2
    )
    stale_update_tool_result = await mcp_protocol_client.call_tool(
        "call_tool",
        {
            "name": "equipment_setup_update",
            "arguments": {
                "id": created_setup_group_payload["id"],
                "expected_version": 1,
                "notes": "stale",
            },
        },
        raise_on_error=False,
    )
    assert stale_update_tool_result.is_error
    stale_error_payload = json.loads(stale_update_tool_result.content[0].text)
    assert stale_error_payload["error"]["code"] == "REVISION_CONFLICT"
    assert (
        await equipment_mcp_caller(
            mcp_protocol_client,
            "setup_get",
            name=" NIGHT ",
        )
        == updated_setup_payload
    )
    assert (
        type(created_setup_group_payload["id"]) is int
        and created_setup_group_payload["id"] > 0
    )
    assert (
        await equipment_mcp_caller(
            mcp_protocol_client,
            "get",
            name="Main",
        )
    )["id"] == equipment_identifiers_by_name["Main"]
    assert (
        await equipment_mcp_caller(
            mcp_protocol_client,
            "usage",
            name="Main",
        )
    )["items"][0]["id"] == created_setup_group_payload["id"]
    assert (
        await equipment_mcp_caller(
            mcp_protocol_client,
            "setup_usage",
            name="Night",
        )
    )["items"] == []
    assert (
        await equipment_mcp_caller(
            mcp_protocol_client,
            "deletion_impact",
            name="Main",
        )
    )["blockers"] == ["equipment_setup"]
    copied_setup_payload = await equipment_mcp_caller(
        mcp_protocol_client,
        "setup_create",
        name="Copy",
        camera_id=equipment_identifiers_by_name["Main"],
    )
    deletion_impact_payload = await equipment_mcp_caller(
        mcp_protocol_client,
        "setup_deletion_impact",
        name="Copy",
    )
    assert type(deletion_impact_payload["confirmation"]) is int
    deletion_impact_payload = (
        await http_client_session.get(
            api_base_url
            + "/equipment-setups/"
            + str(copied_setup_payload["id"])
            + "/deletion-impact",
            headers=protocol_request_headers,
        )
    ).raise_for_status().json()
    delete_http_response = await http_client_session.request(
        "DELETE",
        api_base_url + "/equipment-setups/" + str(copied_setup_payload["id"]),
        headers=protocol_request_headers,
        json={
            "expected_version": 1,
            "confirmation": deletion_impact_payload["confirmation"],
        },
    )
    assert (
        delete_http_response.status_code == 204
        and not delete_http_response.content
    )
    assert (
        await equipment_mcp_caller(
            mcp_protocol_client,
            "get",
            id=equipment_identifiers_by_name["Main"],
        )
    )["usage_summary"] == [
        {"id": created_setup_group_payload["id"], "name": "Night"}
    ]
    host_verification_evidence.update(
        ids=equipment_identifiers_by_name,
        group_id=created_setup_group_payload["id"],
        revision=2,
        conflict_request=stale_error_payload["request_id"],
        delete_status=204,
    )
    return updated_setup_payload


async def verify_isolated_equipment_modes(
    artifact_run_directory,
    verification_mode_name,
    verification_report_payload,
):
    """Run equipment verification in isolated or production mode.

    Args:
        artifact_run_directory: Isolated run directory for generated fixtures.
        verification_mode_name: Selected verification mode.
        verification_report_payload: Report mapping receiving checked observations.
    """
    async with httpx.AsyncClient(
        trust_env=False,
        timeout=10,
    ) as http_client_session:
        if verification_mode_name == "production":
            await run_production_isolation_check(verification_report_payload)
            isolated_host_data = {
                **verification_report_payload,
                "ports": [8188, 8765],
                "root": REPOSITORY_ROOT_PATH / ".artifact/dev-home/.astrophoto",
            }
            async with Client(build_mcp_endpoint_url(isolated_host_data)) as mcp_protocol_client:
                await inspect_isolated_equipment_instance(
                    http_client_session,
                    mcp_protocol_client,
                    isolated_host_data,
                    verification_report_payload,
                )
            return
        prepared_host_fixture = prepare_isolated_host_fixture(artifact_run_directory, "equipment")
        with open_isolated_host(
            artifact_run_directory,
            "equipment",
            prepared_host_fixture,
            verification_report_payload,
        ) as isolated_host_data:
            async with Client(build_mcp_endpoint_url(isolated_host_data)) as mcp_protocol_client:
                await inspect_isolated_equipment_instance(
                    http_client_session,
                    mcp_protocol_client,
                    isolated_host_data,
                    verification_report_payload,
                )
                saved_setup_payload = await update_isolated_equipment_fixture(
                    http_client_session,
                    mcp_protocol_client,
                    isolated_host_data,
                    verification_report_payload,
                )
        with open_isolated_host(
            artifact_run_directory,
            "equipment-reopen",
            prepared_host_fixture,
            verification_report_payload,
        ) as reopened_host_data:
            assert (
                reopened_host_data["instance"] == isolated_host_data["instance"]
                and reopened_host_data["runtime"] != isolated_host_data["runtime"]
            )
            async with Client(build_mcp_endpoint_url(reopened_host_data)) as mcp_protocol_client:
                await inspect_isolated_equipment_instance(
                    http_client_session,
                    mcp_protocol_client,
                    reopened_host_data,
                    verification_report_payload.setdefault("reopen", {}),
                )
                reloaded_setup_payload = (
                    (
                        await http_client_session.get(
                            build_http_endpoint_url(reopened_host_data)
                            + "/equipment-setups/"
                            + str(saved_setup_payload["id"]),
                            headers=build_target_headers(reopened_host_data),
                        )
                    )
                    .raise_for_status()
                    .json()
                )
                reloaded_setup_payload.pop("request_id")
                assert (
                    reloaded_setup_payload
                    == saved_setup_payload
                    == await equipment_mcp_caller(
                        mcp_protocol_client,
                        "setup_get",
                        id=saved_setup_payload["id"],
                    )
                )


if __name__ == "__main__":
    command_argument_parser = argparse.ArgumentParser()
    command_argument_parser.add_argument(
        "mode",
        choices=("isolated", "production"),
    )
    verification_mode_name = command_argument_parser.parse_args().mode
    if not __debug__:
        raise RuntimeError("Acceptance requires assertions")
    artifact_run_directory = (
        END_TO_END_ARTIFACT_ROOT / f"equipment-{verification_mode_name}-{uuid4().hex[:10]}"
    )
    artifact_run_directory.mkdir(parents=True)
    print(artifact_run_directory, flush=True)
    verification_report_payload = {"passed": False}
    try:
        asyncio.run(
            verify_isolated_equipment_modes(
                artifact_run_directory,
                verification_mode_name,
                verification_report_payload,
            )
        )
        verification_report_payload["passed"] = True
    finally:
        (artifact_run_directory / "result.json").write_text(
            json.dumps(verification_report_payload, indent=2),
            encoding="utf-8",
        )
        print(verification_report_payload)
