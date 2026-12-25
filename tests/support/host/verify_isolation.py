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
    validate_loopback_port_available,
    build_lifecycle_child_command,
    prepare_isolated_host_fixture,
)
from tests.support.postgres import open_postgres_connection

LOOPBACK_HOST_ADDRESS = "127.0.0.1"
PREFIX = "/api/astrophoto/v1"
LOCAL_AUTHENTICATION_HEADERS = {"X-AstroPhoto-Local": "1"}
RUNTIME_IDENTIFIER_HEADER = "X-AstroPhoto-Runtime-ID"
INSTANCE_IDENTIFIER_HEADER = "X-AstroPhoto-Instance-ID"


def read(artifact_file_path):
    """Read.

    Args:
        artifact_file_path: Value supplied as artifact file path.
    """
    return json.loads(artifact_file_path.read_text(encoding="utf-8"))


def database(project_root_path, *, is_declared_database_formal=False):
    """Check the database identity of the isolated host.

    Args:
        project_root_path: Value supplied as project root path.
        is_declared_database_formal: Whether declared database formal.
    """
    with open_postgres_connection(project_root_path) as postgres_connection_object:
        database_identity_record = postgres_connection_object.execute("SELECT library_instance_id FROM storage_identity WHERE library_identity_id=1").fetchone()[0]
        assert database_identity_record == read(project_root_path / "database/identity.json")["instance_id"]
        if is_declared_database_formal:
            assert postgres_connection_object.execute("SELECT count(*) FROM pg_tables WHERE tablename='probe'").fetchone()[0] == 0
            return database_identity_record
        recorded_measurement_value, database_version_record = postgres_connection_object.execute("SELECT value,row_version FROM harness.probe WHERE id=1").fetchone()
        return database_identity_record, {"value": recorded_measurement_value, "row_version": database_version_record}


def owner(declared_owner_ports):
    """Owner.

    Args:
        declared_owner_ports: Value supplied as declared owner ports.
    """
    owner_listeners_record_mapping = {
        recorded_entry_measurement.laddr.port: recorded_entry_measurement.pid
        for recorded_entry_measurement in psutil.net_connections(kind="tcp")
        if recorded_entry_measurement.status == psutil.CONN_LISTEN and recorded_entry_measurement.laddr.ip == LOOPBACK_HOST_ADDRESS and recorded_entry_measurement.laddr.port in declared_owner_ports
    }
    assert set(owner_listeners_record_mapping) == set(declared_owner_ports) and len(set(owner_listeners_record_mapping.values())) == 1, owner_listeners_record_mapping
    return owner_listeners_record_mapping[declared_owner_ports[0]]


@contextmanager
def host(benchmark_run_record, benchmark_mode_name, declared_host_prepared, benchmark_report_payload):
    """Host.

    Args:
        benchmark_run_record: Value supplied as benchmark run record.
        benchmark_mode_name: Value supplied as benchmark mode name.
        declared_host_prepared: Value supplied as declared host prepared.
        benchmark_report_payload: Value supplied as benchmark report payload.
    """
    base_reference_record, child_process_environment = declared_host_prepared
    host_ports_record = MANAGED_HOST_PORT_MAPPING[benchmark_mode_name]
    for host_port_record in host_ports_record:
        validate_loopback_port_available((LOOPBACK_HOST_ADDRESS, host_port_record))
    with (benchmark_run_record / f"{benchmark_mode_name}.log").open("wb") as host_log_record:
        worker_process_record_process = subprocess.Popen(
            build_lifecycle_child_command(benchmark_mode_name), cwd=base_reference_record, env=child_process_environment, stdout=host_log_record, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW
        )
        try:
            is_readiness_success_state = benchmark_run_record / f"{benchmark_mode_name}-ready.json"
            host_deadline_record = time.monotonic() + 90
            while not is_readiness_success_state.exists():
                if worker_process_record_process.poll() is not None or time.monotonic() > host_deadline_record:
                    raise RuntimeError(f"Startup failed, inspect {host_log_record.name}")
                time.sleep(0.15)
            serialized_payload_data = read(is_readiness_success_state)
            assert serialized_payload_data["pid"] == owner(host_ports_record)
            assert Path(serialized_payload_data["root"]) == benchmark_run_record / ".astrophoto"
            assert serialized_payload_data["ports"] == list(host_ports_record)
            yield serialized_payload_data
        finally:
            (benchmark_run_record / f"{benchmark_mode_name}-stop").touch()
            try:
                worker_process_record_process.wait(timeout=45)
            except subprocess.TimeoutExpired:
                host_child_record = psutil.Process(worker_process_record_process.pid)
                for host_descendant_record in host_child_record.children(recursive=True):
                    host_descendant_record.terminate()
                worker_process_record_process.terminate()
                worker_process_record_process.wait(timeout=10)
                raise
    assert worker_process_record_process.returncode == 0, host_log_record.name
    for host_port_record in host_ports_record:
        validate_loopback_port_available((LOOPBACK_HOST_ADDRESS, host_port_record))
    with FileLock(benchmark_run_record / ".astrophoto.lock", timeout=0):
        host_final_record = read(benchmark_run_record / f"{benchmark_mode_name}.json")
        if benchmark_mode_name in EQUIPMENT_HOST_SCENARIOS or benchmark_mode_name in MEDIA_IMPORT_HOST_SCENARIOS:
            host_current_record, persisted_record_value = database(benchmark_run_record / ".astrophoto", is_declared_database_formal=True), None
        else:
            host_current_record, persisted_record_value = database(benchmark_run_record / ".astrophoto")
        assert host_current_record == host_final_record["instance"]
    benchmark_report_payload[benchmark_mode_name] = {
        "storage": host_final_record["after_main"],
        "listener": host_final_record["listener_after_main"],
        "runtime": host_final_record["runtime"],
        "instance": host_current_record,
        "record": persisted_record_value,
        "ports_rebound": list(host_ports_record),
        "lock_reacquired": True,
    }
    if benchmark_mode_name == "pair-a":
        assert host_final_record["drain"]["blocked_until_release"] and host_final_record["drain"]["lock_reacquired_in_process"]
        assert persisted_record_value == host_final_record["drain"]["commit"] == {"value": "controlled", "row_version": 3}


def target(serialized_payload_data):
    """Target.

    Args:
        serialized_payload_data: Value supplied as serialized payload data.
    """
    return {**LOCAL_AUTHENTICATION_HEADERS, RUNTIME_IDENTIFIER_HEADER: serialized_payload_data["runtime"], INSTANCE_IDENTIFIER_HEADER: serialized_payload_data["instance"]}


def endpoint(serialized_payload_data):
    """Endpoint.

    Args:
        serialized_payload_data: Value supplied as serialized payload data.
    """
    return f"http://{LOOPBACK_HOST_ADDRESS}:{serialized_payload_data['ports'][0]}{PREFIX}"


def url(serialized_payload_data):
    """URL.

    Args:
        serialized_payload_data: Value supplied as serialized payload data.
    """
    return f"http://{LOOPBACK_HOST_ADDRESS}:{serialized_payload_data['ports'][1]}/mcp"


async def verify_record(http_client_session, serialized_payload_data, expected_outcome_value):
    """Verify record.

    Args:
        http_client_session: Value supplied as HTTP client session.
        serialized_payload_data: Value supplied as serialized payload data.
        expected_outcome_value: Value supplied as expected outcome value.
    """
    assert owner(serialized_payload_data["ports"]) == serialized_payload_data["pid"]
    operation_status_value = (await http_client_session.get(endpoint(serialized_payload_data) + "/status", headers=LOCAL_AUTHENTICATION_HEADERS)).raise_for_status().json()
    assert operation_status_value["runtime_id"] == serialized_payload_data["runtime"] and operation_status_value["storage"]["instance_id"] == serialized_payload_data["instance"]
    record_details_record = (await http_client_session.get(endpoint(serialized_payload_data) + "/mcp", headers=target(serialized_payload_data))).raise_for_status().json()
    assert record_details_record["url"] == url(serialized_payload_data)
    http_response_payload = (await http_client_session.get(endpoint(serialized_payload_data) + "/test/probe", headers=target(serialized_payload_data))).raise_for_status().json()
    http_response_payload.pop("request_id")
    async with Client(url(serialized_payload_data)) as mcp_protocol_client:
        assert "probe" in (await mcp_protocol_client.call_tool("usage_guide", {})).content[0].text
        record_categories_record = (await mcp_protocol_client.call_tool("list_tool_categories", {})).structured_content
        assert [recorded_entry_measurement["name"] for recorded_entry_measurement in record_categories_record["categories"]] == ["probe"]
        operation_result_record = await mcp_protocol_client.call_tool("call_tool", {"name": "probe_get"})
    assert database(Path(serialized_payload_data["root"])) == (serialized_payload_data["instance"], expected_outcome_value)
    assert http_response_payload == operation_result_record.structured_content == expected_outcome_value


async def reject(http_client_session, declared_reject_destination, declared_reject_headers, workflow_stage_name, declared_reject_version=1):
    """Reject.

    Args:
        http_client_session: Value supplied as HTTP client session.
        declared_reject_destination: Value supplied as declared reject destination.
        declared_reject_headers: Value supplied as declared reject headers.
        workflow_stage_name: Value supplied as workflow stage name.
        declared_reject_version: Value supplied as declared reject version.
    """
    http_response_payload = await http_client_session.patch(
        endpoint(declared_reject_destination) + "/test/probe", headers=declared_reject_headers, json={"value": "wrong", "expected_version": declared_reject_version}
    )
    raised_error_value = http_response_payload.json()["error"]
    assert http_response_payload.status_code == 409 and raised_error_value["code"] == "TARGET_INSTANCE_MISMATCH" and raised_error_value["stage"] == workflow_stage_name
    return {"http": http_response_payload.status_code, "stage": workflow_stage_name, "request_id": http_response_payload.headers["X-Request-ID"]}


async def pair(benchmark_run_record, benchmark_report_payload):
    """Pair.

    Args:
        benchmark_run_record: Value supplied as benchmark run record.
        benchmark_report_payload: Value supplied as benchmark report payload.
    """
    pair_aroot_record, pair_broot_record = benchmark_run_record.with_name(benchmark_run_record.name + "-a"), benchmark_run_record.with_name(benchmark_run_record.name + "-b")
    pair_before_record = {"value": "before", "row_version": 1}
    pair_left_record = {"value": "only-a", "row_version": 2}
    pair_right_record = {"value": "only-b", "row_version": 2}
    for pair_port_record in (*PAIRED_HOST_PORT_MAPPING["pair-a"], *PAIRED_HOST_PORT_MAPPING["pair-b"]):
        validate_loopback_port_available((LOOPBACK_HOST_ADDRESS, pair_port_record))
    for project_root_path in (pair_aroot_record, pair_broot_record):
        project_root_path.mkdir()
    async with httpx.AsyncClient(trust_env=False, timeout=10) as http_client_session:
        with host(pair_aroot_record, "pair-a", prepare_isolated_host_fixture(pair_aroot_record, "pair-a"), benchmark_report_payload) as pair_activation_state_record:
            pair_prepared_record = prepare_isolated_host_fixture(pair_broot_record, "pair-b")
            with host(pair_broot_record, "pair-b", pair_prepared_record, benchmark_report_payload) as pair_b_record:
                assert pair_activation_state_record["instance"] != pair_b_record["instance"] and pair_activation_state_record["runtime"] != pair_b_record["runtime"]
                await asyncio.gather(verify_record(http_client_session, pair_activation_state_record, pair_before_record), verify_record(http_client_session, pair_b_record, pair_before_record))
                benchmark_report_payload["rejects"] = [
                    await reject(http_client_session, pair_b_record, target(pair_activation_state_record), "check_runtime"),
                    await reject(http_client_session, pair_b_record, {**target(pair_b_record), INSTANCE_IDENTIFIER_HEADER: pair_activation_state_record["instance"]}, "check_instance"),
                    await reject(http_client_session, pair_activation_state_record, {**target(pair_activation_state_record), INSTANCE_IDENTIFIER_HEADER: pair_b_record["instance"]}, "check_instance"),
                ]
                async with Client(url(pair_activation_state_record)) as protocol_client_session:
                    operation_result_record = await protocol_client_session.call_tool(
                        "call_tool", {"name": "probe_set", "arguments": {"value": "only-a", "expected_version": 1}}
                    )
                    assert operation_result_record.structured_content == pair_left_record
                await verify_record(http_client_session, pair_b_record, pair_before_record)
                (
                    await http_client_session.patch(endpoint(pair_b_record) + "/test/probe", headers=target(pair_b_record), json={"value": "only-b", "expected_version": 1})
                ).raise_for_status()
                await asyncio.gather(verify_record(http_client_session, pair_activation_state_record, pair_left_record), verify_record(http_client_session, pair_b_record, pair_right_record))
                benchmark_report_payload["concurrent_hosts"] = {"a": pair_left_record, "b": pair_right_record}
            assert benchmark_report_payload["pair-b"]["record"] == pair_right_record
            with host(pair_broot_record, "pair-reopen", pair_prepared_record, benchmark_report_payload) as pair_reopened_record:
                assert pair_reopened_record["instance"] == pair_b_record["instance"] and pair_reopened_record["runtime"] != pair_b_record["runtime"]
                benchmark_report_payload["rejects"].append(await reject(http_client_session, pair_reopened_record, target(pair_b_record), "check_runtime", declared_reject_version=2))
                await asyncio.gather(verify_record(http_client_session, pair_activation_state_record, pair_left_record), verify_record(http_client_session, pair_reopened_record, pair_right_record))


async def production(benchmark_report_payload):
    # Never send a valid mutation, even if a test route was accidentally exposed.
    """Production.

    Args:
        benchmark_report_payload: Value supplied as benchmark report payload.
    """
    production_ports_record = (8188, 8765)
    production_pid_record = owner(production_ports_record)
    production_identity_record = database(REPOSITORY_ROOT_PATH / ".artifact/dev-home/.astrophoto", is_declared_database_formal=True)
    async with httpx.AsyncClient(trust_env=False, timeout=10) as http_client_session:
        base_reference_record = f"http://{LOOPBACK_HOST_ADDRESS}:8188{PREFIX}"
        operation_status_value = (await http_client_session.get(base_reference_record + "/status", headers=LOCAL_AUTHENTICATION_HEADERS)).raise_for_status().json()
        assert operation_status_value["storage"]["instance_id"] == production_identity_record
        production_headers_record = {**LOCAL_AUTHENTICATION_HEADERS, RUNTIME_IDENTIFIER_HEADER: operation_status_value["runtime_id"], INSTANCE_IDENTIFIER_HEADER: production_identity_record}
        production_details_record = (await http_client_session.get(base_reference_record + "/mcp", headers=production_headers_record)).raise_for_status().json()
        assert production_details_record["url"] == f"http://{LOOPBACK_HOST_ADDRESS}:8765/mcp"
        benchmark_report_payload.update(pid=production_pid_record, instance=production_identity_record, runtime=operation_status_value["runtime_id"])
        for production_prefix_record in (PREFIX, "/astrophoto/v1"):
            for production_method_record in ("GET", "PATCH"):
                http_response_payload = await http_client_session.request(production_method_record, f"http://{LOOPBACK_HOST_ADDRESS}:8188{production_prefix_record}/test/probe", headers=production_headers_record)
                # ComfyUI's catch-all static resource can return 405 for unknown PATCH paths.
                production_control_record = await http_client_session.request(production_method_record, f"http://{LOOPBACK_HOST_ADDRESS}:8188{production_prefix_record}/test/{uuid4().hex}", headers=production_headers_record)
                is_operation_allowed_state = sorted(recorded_entry_measurement.strip() for recorded_entry_measurement in http_response_payload.headers.get("allow", "").split(",") if recorded_entry_measurement)
                benchmark_report_payload[production_method_record + " " + production_prefix_record] = {"status": http_response_payload.status_code, "control": production_control_record.status_code, "allow": is_operation_allowed_state}
                assert http_response_payload.status_code == production_control_record.status_code
                assert http_response_payload.status_code in ((404,) if production_method_record == "GET" else (404, 405))
                assert is_operation_allowed_state == sorted(recorded_entry_measurement.strip() for recorded_entry_measurement in production_control_record.headers.get("allow", "").split(",") if recorded_entry_measurement)
                assert "PATCH" not in is_operation_allowed_state and "X-Request-ID" not in http_response_payload.headers
    assert owner(production_ports_record) == production_pid_record
    async with Client(production_details_record["url"]) as protocol_client_session:
        production_guide_record = (await protocol_client_session.call_tool("usage_guide", {})).content[0].text
        production_categories_record = (await protocol_client_session.call_tool("list_tool_categories", {})).structured_content["categories"]
        production_tools_record_values = [production_timestamp_value_record.name for production_timestamp_value_record in await protocol_client_session.list_tools()]
        assert "probe" not in production_guide_record.lower() and all(production_configuration_record["name"] != "probe" for production_configuration_record in production_categories_record)
        assert not {"probe_set", "probe_get"}.intersection(production_tools_record_values)
        benchmark_report_payload.update(tools=production_tools_record_values, categories=production_categories_record)
        for descriptive_name_text, parsed_argument_values in (
            ("list_category_tools", {"category": "probe"}),
            ("probe_get", {}),
            ("probe_set", {}),
            ("call_tool", {"name": "probe_get"}),
            ("call_tool", {"name": "probe_set"}),
        ):
            operation_result_record = await protocol_client_session.call_tool(descriptive_name_text, parsed_argument_values, raise_on_error=False)
            diagnostic_code_value = json.loads(operation_result_record.content[0].text)["error"]["code"]
            assert operation_result_record.is_error and diagnostic_code_value == ("UNKNOWN_CATEGORY" if descriptive_name_text == "list_category_tools" else "UNKNOWN_TOOL")
            benchmark_report_payload[descriptive_name_text + ":" + parsed_argument_values.get("name", "")] = diagnostic_code_value


if __name__ == "__main__":
    parser_record_value = argparse.ArgumentParser()
    parser_record_value.add_argument("mode", choices=("pair", "production"))
    benchmark_mode_name = parser_record_value.parse_args().mode
    if not __debug__:
        raise RuntimeError("Acceptance requires assertions")
    sys.path.insert(0, str(REPOSITORY_ROOT_PATH / "src"))
    from astrophoto.core.filesystem.paths import resolve_checked_path

    managed_directory_path = resolve_checked_path(END_TO_END_ARTIFACT_ROOT / f"{benchmark_mode_name}-{uuid4().hex[:10]}")
    managed_directory_path.mkdir(parents=True)
    print(managed_directory_path, flush=True)
    evidence_record_value = {"passed": False}
    try:
        asyncio.run(pair(managed_directory_path, evidence_record_value) if benchmark_mode_name == "pair" else production(evidence_record_value))
        evidence_record_value["passed"] = True
    finally:
        (managed_directory_path / "result.json").write_text(json.dumps(evidence_record_value, indent=2), encoding="utf-8")
        print(evidence_record_value)
