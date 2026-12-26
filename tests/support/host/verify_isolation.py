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
    END_TO_END_ARTIFACT_ROOT,
    EQUIPMENT_HOST_SCENARIOS,
    MANAGED_HOST_PORT_MAPPING,
    MEDIA_IMPORT_HOST_SCENARIOS,
    PAIRED_HOST_PORT_MAPPING,
    REPOSITORY_ROOT_PATH,
    build_lifecycle_child_command,
    prepare_isolated_host_fixture,
    validate_loopback_port_available,
)
from tests.support.postgres import open_postgres_connection

LOOPBACK_HOST_ADDRESS = "127.0.0.1"
HTTP_API_PREFIX = "/api/astrophoto/v1"
LOCAL_AUTHENTICATION_HEADERS = {"X-AstroPhoto-Local": "1"}
RUNTIME_IDENTIFIER_HEADER = "X-AstroPhoto-Runtime-ID"
INSTANCE_IDENTIFIER_HEADER = "X-AstroPhoto-Instance-ID"


def read_json_artifact(artifact_file_path):
    """Read one JSON artifact from a filesystem path.

    Args:
        artifact_file_path: Filesystem path of the JSON artifact to decode.

    Returns:
        Decoded JSON record from the artifact file.
    """
    return json.loads(artifact_file_path.read_text(encoding="utf-8"))


def read_database_identity(project_root_path, *, is_declared_database_formal=False):
    """Read database identity and probe evidence from an isolated host.

    Args:
        project_root_path: Isolated project root containing the database connection.
        is_declared_database_formal: Whether the database stores formal scenario data.

    Returns:
        Instance identifier and, for non-formal databases, the persisted probe record.
    """
    with open_postgres_connection(project_root_path) as postgres_connection_object:
        library_instance_id = postgres_connection_object.execute("SELECT library_instance_id FROM storage_identity WHERE library_identity_id=1").fetchone()[0]
        assert library_instance_id == read_json_artifact(project_root_path / "database/identity.json")["instance_id"]
        if is_declared_database_formal:
            assert postgres_connection_object.execute("SELECT count(*) FROM pg_tables WHERE tablename='probe'").fetchone()[0] == 0
            return library_instance_id
        stored_probe_value, probe_row_version = postgres_connection_object.execute("SELECT value,row_version FROM harness.probe WHERE id=1").fetchone()
        return library_instance_id, {"value": stored_probe_value, "row_version": probe_row_version}


def resolve_port_owner_process(declared_owner_ports):
    """Resolve the single process that owns the declared loopback ports.

    Args:
        declared_owner_ports: Loopback listener ports expected to share one owner.

    Returns:
        Process identifier owning every declared listener port.
    """
    process_ids_by_port = {
        socket_connection_record.laddr.port: socket_connection_record.pid
        for socket_connection_record in psutil.net_connections(kind="tcp")
        if socket_connection_record.status == psutil.CONN_LISTEN and socket_connection_record.laddr.ip == LOOPBACK_HOST_ADDRESS and socket_connection_record.laddr.port in declared_owner_ports
    }
    assert set(process_ids_by_port) == set(declared_owner_ports) and len(set(process_ids_by_port.values())) == 1, process_ids_by_port
    return process_ids_by_port[declared_owner_ports[0]]


@contextmanager
def open_isolated_host(benchmark_run_record, benchmark_mode_name, declared_host_prepared, benchmark_report_payload):
    """Launch one isolated host lifetime and capture its readiness evidence.

    Args:
        benchmark_run_record: Artifact directory owning this host scenario.
        benchmark_mode_name: Isolation scenario selected for the host process.
        declared_host_prepared: Prepared repository root and child environment.
        benchmark_report_payload: Shared report mapping receiving host results.
    """
    host_base_path, child_process_environment = declared_host_prepared
    host_listener_ports = MANAGED_HOST_PORT_MAPPING[benchmark_mode_name]
    for host_listener_port in host_listener_ports:
        validate_loopback_port_available((LOOPBACK_HOST_ADDRESS, host_listener_port))
    with (benchmark_run_record / f"{benchmark_mode_name}.log").open("wb") as host_log_stream:
        isolated_host_process = subprocess.Popen(
            build_lifecycle_child_command(benchmark_mode_name), cwd=host_base_path, env=child_process_environment, stdout=host_log_stream, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW
        )
        try:
            host_readiness_path = benchmark_run_record / f"{benchmark_mode_name}-ready.json"
            startup_deadline_seconds = time.monotonic() + 90
            while not host_readiness_path.exists():
                if isolated_host_process.poll() is not None or time.monotonic() > startup_deadline_seconds:
                    raise RuntimeError(f"Startup failed, inspect {host_log_stream.name}")
                time.sleep(0.15)
            host_readiness_payload = read_json_artifact(host_readiness_path)
            assert host_readiness_payload["pid"] == resolve_port_owner_process(host_listener_ports)
            assert Path(host_readiness_payload["root"]) == benchmark_run_record / ".astrophoto"
            assert host_readiness_payload["ports"] == list(host_listener_ports)
            yield host_readiness_payload
        finally:
            (benchmark_run_record / f"{benchmark_mode_name}-stop").touch()
            try:
                isolated_host_process.wait(timeout=45)
            except subprocess.TimeoutExpired:
                host_process_handle = psutil.Process(isolated_host_process.pid)
                for host_descendant_process in host_process_handle.children(recursive=True):
                    host_descendant_process.terminate()
                isolated_host_process.terminate()
                isolated_host_process.wait(timeout=10)
                raise
    assert isolated_host_process.returncode == 0, host_log_stream.name
    for host_listener_port in host_listener_ports:
        validate_loopback_port_available((LOOPBACK_HOST_ADDRESS, host_listener_port))
    with FileLock(benchmark_run_record / ".astrophoto.lock", timeout=0):
        host_final_record = read_json_artifact(benchmark_run_record / f"{benchmark_mode_name}.json")
        if benchmark_mode_name in EQUIPMENT_HOST_SCENARIOS or benchmark_mode_name in MEDIA_IMPORT_HOST_SCENARIOS:
            library_instance_id, persisted_probe_record = read_database_identity(benchmark_run_record / ".astrophoto", is_declared_database_formal=True), None
        else:
            library_instance_id, persisted_probe_record = read_database_identity(benchmark_run_record / ".astrophoto")
        assert library_instance_id == host_final_record["instance"]
    benchmark_report_payload[benchmark_mode_name] = {
        "storage": host_final_record["after_main"],
        "listener": host_final_record["listener_after_main"],
        "runtime": host_final_record["runtime"],
        "instance": library_instance_id,
        "record": persisted_probe_record,
        "ports_rebound": list(host_listener_ports),
        "lock_reacquired": True,
    }
    if benchmark_mode_name == "pair-a":
        assert host_final_record["drain"]["blocked_until_release"] and host_final_record["drain"]["lock_reacquired_in_process"]
        assert persisted_probe_record == host_final_record["drain"]["commit"] == {"value": "controlled", "row_version": 3}


def build_target_headers(serialized_payload_data):
    """Build target identity headers for one isolated host activation.

    Args:
        serialized_payload_data: Activation metadata identifying runtime and instance.

    Returns:
        Request headers targeting the isolated runtime and storage instance.
    """
    return {**LOCAL_AUTHENTICATION_HEADERS, RUNTIME_IDENTIFIER_HEADER: serialized_payload_data["runtime"], INSTANCE_IDENTIFIER_HEADER: serialized_payload_data["instance"]}


def build_http_endpoint_url(serialized_payload_data):
    """Build the isolated HTTP API endpoint URL.

    Args:
        serialized_payload_data: Activation metadata containing the HTTP listener port.

    Returns:
        Loopback HTTP API endpoint URL for the isolated host.
    """
    return f"http://{LOOPBACK_HOST_ADDRESS}:{serialized_payload_data['ports'][0]}{HTTP_API_PREFIX}"


def build_mcp_endpoint_url(serialized_payload_data):
    """Build the isolated MCP listener URL.

    Args:
        serialized_payload_data: Activation metadata containing the MCP listener port.

    Returns:
        Loopback MCP endpoint URL for the isolated host.
    """
    return f"http://{LOOPBACK_HOST_ADDRESS}:{serialized_payload_data['ports'][1]}/mcp"


async def verify_host_record_contract(http_client_session, serialized_payload_data, expected_outcome_value):
    """Verify HTTP and MCP access to one isolated host record.

    Args:
        http_client_session: Async HTTP client querying the isolated host endpoints.
        serialized_payload_data: Activation metadata describing the live host.
        expected_outcome_value: Probe record expected from HTTP, MCP, and storage.
    """
    assert resolve_port_owner_process(serialized_payload_data["ports"]) == serialized_payload_data["pid"]
    operation_status_value = (await http_client_session.get(build_http_endpoint_url(serialized_payload_data) + "/status", headers=LOCAL_AUTHENTICATION_HEADERS)).raise_for_status().json()
    assert operation_status_value["runtime_id"] == serialized_payload_data["runtime"] and operation_status_value["storage"]["instance_id"] == serialized_payload_data["instance"]
    listener_details_payload = (await http_client_session.get(build_http_endpoint_url(serialized_payload_data) + "/mcp", headers=build_target_headers(serialized_payload_data))).raise_for_status().json()
    assert listener_details_payload["url"] == build_mcp_endpoint_url(serialized_payload_data)
    http_response_payload = (await http_client_session.get(build_http_endpoint_url(serialized_payload_data) + "/test/probe", headers=build_target_headers(serialized_payload_data))).raise_for_status().json()
    http_response_payload.pop("request_id")
    async with Client(build_mcp_endpoint_url(serialized_payload_data)) as mcp_protocol_client:
        assert "probe" in (await mcp_protocol_client.call_tool("usage_guide", {})).content[0].text
        tool_categories_payload = (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content
        assert [tool_category_record["name"] for tool_category_record in tool_categories_payload["categories"]] == ["probe"]
        operation_result_record = await mcp_protocol_client.call_tool("call_tool", {"name": "probe_get"})
    assert read_database_identity(Path(serialized_payload_data["root"])) == (serialized_payload_data["instance"], expected_outcome_value)
    assert http_response_payload == operation_result_record.structured_content == expected_outcome_value


async def verify_rejected_target_request(http_client_session, declared_reject_destination, declared_reject_headers, workflow_stage_name, declared_reject_version=1):
    """Verify a mismatched target write is rejected at the declared boundary.

    Args:
        http_client_session: Async HTTP client submitting the mismatched write.
        declared_reject_destination: Host activation targeted by the rejected request.
        declared_reject_headers: Identity headers that intentionally disagree with the target.
        workflow_stage_name: Boundary stage expected to reject the request.
        declared_reject_version: Record version supplied to the rejected mutation.

    Returns:
        Public rejection evidence from the mismatched target request.
    """
    http_response_payload = await http_client_session.patch(
        build_http_endpoint_url(declared_reject_destination) + "/test/probe", headers=declared_reject_headers, json={"value": "wrong", "expected_version": declared_reject_version}
    )
    raised_error_value = http_response_payload.json()["error"]
    assert http_response_payload.status_code == 409 and raised_error_value["code"] == "TARGET_INSTANCE_MISMATCH" and raised_error_value["stage"] == workflow_stage_name
    return {"http": http_response_payload.status_code, "stage": workflow_stage_name, "request_id": http_response_payload.headers["X-Request-ID"]}


async def run_isolated_pair_scenario(benchmark_run_record, benchmark_report_payload):
    """Exercise two isolated hosts concurrently and across reopen.

    Args:
        benchmark_run_record: Artifact directory hosting paired project roots.
        benchmark_report_payload: Shared report mapping receiving isolation evidence.
    """
    first_host_root, second_host_root = benchmark_run_record.with_name(benchmark_run_record.name + "-a"), benchmark_run_record.with_name(benchmark_run_record.name + "-b")
    pair_before_record = {"value": "before", "row_version": 1}
    pair_left_record = {"value": "only-a", "row_version": 2}
    pair_right_record = {"value": "only-b", "row_version": 2}
    for pair_port_record in (*PAIRED_HOST_PORT_MAPPING["pair-a"], *PAIRED_HOST_PORT_MAPPING["pair-b"]):
        validate_loopback_port_available((LOOPBACK_HOST_ADDRESS, pair_port_record))
    for project_root_path in (first_host_root, second_host_root):
        project_root_path.mkdir()
    async with httpx.AsyncClient(trust_env=False, timeout=10) as http_client_session:
        with open_isolated_host(first_host_root, "pair-a", prepare_isolated_host_fixture(first_host_root, "pair-a"), benchmark_report_payload) as pair_activation_state_record:
            second_host_fixture = prepare_isolated_host_fixture(second_host_root, "pair-b")
            with open_isolated_host(second_host_root, "pair-b", second_host_fixture, benchmark_report_payload) as pair_b_record:
                assert pair_activation_state_record["instance"] != pair_b_record["instance"] and pair_activation_state_record["runtime"] != pair_b_record["runtime"]
                await asyncio.gather(verify_host_record_contract(http_client_session, pair_activation_state_record, pair_before_record), verify_host_record_contract(http_client_session, pair_b_record, pair_before_record))
                benchmark_report_payload["rejects"] = [
                    await verify_rejected_target_request(http_client_session, pair_b_record, build_target_headers(pair_activation_state_record), "check_runtime"),
                    await verify_rejected_target_request(http_client_session, pair_b_record, {**build_target_headers(pair_b_record), INSTANCE_IDENTIFIER_HEADER: pair_activation_state_record["instance"]}, "check_instance"),
                    await verify_rejected_target_request(http_client_session, pair_activation_state_record, {**build_target_headers(pair_activation_state_record), INSTANCE_IDENTIFIER_HEADER: pair_b_record["instance"]}, "check_instance"),
                ]
                async with Client(build_mcp_endpoint_url(pair_activation_state_record)) as protocol_client_session:
                    operation_result_record = await protocol_client_session.call_tool(
                        "call_tool", {"name": "probe_set", "arguments": {"value": "only-a", "expected_version": 1}}
                    )
                    assert operation_result_record.structured_content == pair_left_record
                await verify_host_record_contract(http_client_session, pair_b_record, pair_before_record)
                (
                    await http_client_session.patch(build_http_endpoint_url(pair_b_record) + "/test/probe", headers=build_target_headers(pair_b_record), json={"value": "only-b", "expected_version": 1})
                ).raise_for_status()
                await asyncio.gather(verify_host_record_contract(http_client_session, pair_activation_state_record, pair_left_record), verify_host_record_contract(http_client_session, pair_b_record, pair_right_record))
                benchmark_report_payload["concurrent_hosts"] = {"a": pair_left_record, "b": pair_right_record}
            assert benchmark_report_payload["pair-b"]["record"] == pair_right_record
            with open_isolated_host(second_host_root, "pair-reopen", second_host_fixture, benchmark_report_payload) as pair_reopened_record:
                assert pair_reopened_record["instance"] == pair_b_record["instance"] and pair_reopened_record["runtime"] != pair_b_record["runtime"]
                benchmark_report_payload["rejects"].append(await verify_rejected_target_request(http_client_session, pair_reopened_record, build_target_headers(pair_b_record), "check_runtime", declared_reject_version=2))
                await asyncio.gather(verify_host_record_contract(http_client_session, pair_activation_state_record, pair_left_record), verify_host_record_contract(http_client_session, pair_reopened_record, pair_right_record))


async def run_production_isolation_check(benchmark_report_payload):
    """Verify production exposes no test probe or writable test route.

    Args:
        benchmark_report_payload: Shared report mapping receiving production evidence.
    """
    # Never send a valid mutation, even if a test route was accidentally exposed.
    production_listener_ports = (8188, 8765)
    production_process_id = resolve_port_owner_process(production_listener_ports)
    production_instance_id = read_database_identity(REPOSITORY_ROOT_PATH / ".artifact/dev-home/.astrophoto", is_declared_database_formal=True)
    async with httpx.AsyncClient(trust_env=False, timeout=10) as http_client_session:
        production_api_url = f"http://{LOOPBACK_HOST_ADDRESS}:8188{HTTP_API_PREFIX}"
        status_response_payload = (await http_client_session.get(production_api_url + "/status", headers=LOCAL_AUTHENTICATION_HEADERS)).raise_for_status().json()
        assert status_response_payload["storage"]["instance_id"] == production_instance_id
        production_request_headers = {**LOCAL_AUTHENTICATION_HEADERS, RUNTIME_IDENTIFIER_HEADER: status_response_payload["runtime_id"], INSTANCE_IDENTIFIER_HEADER: production_instance_id}
        listener_details_payload = (await http_client_session.get(production_api_url + "/mcp", headers=production_request_headers)).raise_for_status().json()
        assert listener_details_payload["url"] == f"http://{LOOPBACK_HOST_ADDRESS}:8765/mcp"
        benchmark_report_payload.update(pid=production_process_id, instance=production_instance_id, runtime=status_response_payload["runtime_id"])
        for production_api_prefix in (HTTP_API_PREFIX, "/astrophoto/v1"):
            for probe_http_method in ("GET", "PATCH"):
                probe_http_response = await http_client_session.request(probe_http_method, f"http://{LOOPBACK_HOST_ADDRESS}:8188{production_api_prefix}/test/probe", headers=production_request_headers)
                # ComfyUI's catch-all static resource can return 405 for unknown PATCH paths.
                control_http_response = await http_client_session.request(probe_http_method, f"http://{LOOPBACK_HOST_ADDRESS}:8188{production_api_prefix}/test/{uuid4().hex}", headers=production_request_headers)
                allowed_http_methods = sorted(http_method_name.strip() for http_method_name in probe_http_response.headers.get("allow", "").split(",") if http_method_name)
                benchmark_report_payload[probe_http_method + " " + production_api_prefix] = {"status": probe_http_response.status_code, "control": control_http_response.status_code, "allow": allowed_http_methods}
                assert probe_http_response.status_code == control_http_response.status_code
                assert probe_http_response.status_code in ((404,) if probe_http_method == "GET" else (404, 405))
                assert allowed_http_methods == sorted(http_method_name.strip() for http_method_name in control_http_response.headers.get("allow", "").split(",") if http_method_name)
                assert "PATCH" not in allowed_http_methods and "X-Request-ID" not in probe_http_response.headers
    assert resolve_port_owner_process(production_listener_ports) == production_process_id
    async with Client(listener_details_payload["url"]) as protocol_client_session:
        production_guide_text = (await protocol_client_session.call_tool("usage_guide", {})).content[0].text
        production_tool_categories = (await protocol_client_session.call_tool("list_tool_categories", {})).structured_content["categories"]
        production_tool_names = [public_tool_definition.name for public_tool_definition in await protocol_client_session.list_tools()]
        assert "probe" not in production_guide_text.lower() and all(tool_category_record["name"] != "probe" for tool_category_record in production_tool_categories)
        assert not {"probe_set", "probe_get"}.intersection(production_tool_names)
        benchmark_report_payload.update(tools=production_tool_names, categories=production_tool_categories)
        for requested_tool_name, requested_tool_arguments in (
            ("list_category_tools", {"category": "probe"}),
            ("probe_get", {}),
            ("probe_set", {}),
            ("call_tool", {"name": "probe_get"}),
            ("call_tool", {"name": "probe_set"}),
        ):
            rejected_tool_result = await protocol_client_session.call_tool(requested_tool_name, requested_tool_arguments, raise_on_error=False)
            rejection_error_code = json.loads(rejected_tool_result.content[0].text)["error"]["code"]
            assert rejected_tool_result.is_error and rejection_error_code == ("UNKNOWN_CATEGORY" if requested_tool_name == "list_category_tools" else "UNKNOWN_TOOL")
            benchmark_report_payload[requested_tool_name + ":" + requested_tool_arguments.get("name", "")] = rejection_error_code


if __name__ == "__main__":
    command_argument_parser = argparse.ArgumentParser()
    command_argument_parser.add_argument("mode", choices=("pair", "production"))
    benchmark_mode_name = command_argument_parser.parse_args().mode
    if not __debug__:
        raise RuntimeError("Acceptance requires assertions")
    sys.path.insert(0, str(REPOSITORY_ROOT_PATH / "src"))
    from astrophoto.core.filesystem.paths import resolve_checked_path

    managed_directory_path = resolve_checked_path(END_TO_END_ARTIFACT_ROOT / f"{benchmark_mode_name}-{uuid4().hex[:10]}")
    managed_directory_path.mkdir(parents=True)
    print(managed_directory_path, flush=True)
    verification_report_payload = {"passed": False}
    try:
        asyncio.run(run_isolated_pair_scenario(managed_directory_path, verification_report_payload) if benchmark_mode_name == "pair" else run_production_isolation_check(verification_report_payload))
        verification_report_payload["passed"] = True
    finally:
        (managed_directory_path / "result.json").write_text(json.dumps(verification_report_payload, indent=2), encoding="utf-8")
        print(verification_report_payload)
