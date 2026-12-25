"""Opt-in isolated Windows host. The joint window requires the frontend-mcp build."""

import _thread
import asyncio
import http.client
import json
import os
import runpy
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4

from filelock import FileLock

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tests.support.host.environment import (
    COMFYUI_HOST_ROOT_PATH,
    END_TO_END_ARTIFACT_ROOT,
    EQUIPMENT_HOST_SCENARIOS,
    HTTP_LISTENER_ADDRESS,
    MANAGED_HOST_PORT_MAPPING,
    MCP_LISTENER_PORT,
    MCP_LISTENER_URL,
    MEDIA_IMPORT_HOST_SCENARIOS,
    PAIRED_HOST_PORT_MAPPING,
    PROBE_HOST_SCENARIOS,
    REPOSITORY_ROOT_PATH,
    WINDOW_HOST_SCENARIOS,
    build_lifecycle_child_command,
    prepare_isolated_host_fixture,
    validate_loopback_port_available,
)


async def inspect_host_lifecycle(benchmark_mode_name, project_root_path):
    """Collect the host state needed to verify the lifecycle probe.

    Args:
        benchmark_mode_name: Lifecycle scenario whose child process is being inspected.
        project_root_path: Isolated project directory containing the active host data.
    """
    from server import PromptServer

    from astrophoto.core.errors.catalog import ApplicationErrorCode
    from astrophoto.core.errors.exceptions import AstroPhotoError
    from astrophoto.host.extension import _HOST_APPLICATION_KEY

    isolated_application_instance = PromptServer.instance.app[_HOST_APPLICATION_KEY]
    assert (
        isolated_application_instance.effective_runtime_settings.library_root_path
        == project_root_path
        and isolated_application_instance.library_storage_manager.library_lifecycle_status
        == "ready"
    )
    assert not any(descriptive_name_text.split(".", 1)[0] == "astrophoto_old" for descriptive_name_text in sys.modules)
    host_instance_record = isolated_application_instance.library_storage_manager.library_instance_identifier
    if benchmark_mode_name in WINDOW_HOST_SCENARIOS or benchmark_mode_name in MANAGED_HOST_PORT_MAPPING or benchmark_mode_name == "listener":
        import folder_paths
        import nodes

        host_custom_record = project_root_path.parent / "host/custom_nodes"
        assert [Path(host_parameter_record) for host_parameter_record in folder_paths.get_folder_paths("custom_nodes")] == [host_custom_record]
        loaded_module_paths = [Path(host_parameter_record) for host_parameter_record in nodes.LOADED_MODULE_DIRS.values() if Path(host_parameter_record).is_relative_to(host_custom_record)]
        assert loaded_module_paths == [host_custom_record / "isolated"]
        if benchmark_mode_name == "joint":
            assert Path(nodes.EXTENSION_WEB_DIRS["isolated"]) == host_custom_record / "isolated/web"
        if benchmark_mode_name in PROBE_HOST_SCENARIOS or benchmark_mode_name in MANAGED_HOST_PORT_MAPPING:
            async with asyncio.timeout(15):
                while (
                    isolated_application_instance.mcp_listener_controller.read_listener_summary().listener_lifecycle_status
                    == "starting"
                ):
                    await asyncio.sleep(0.05)
            host_port_record = MANAGED_HOST_PORT_MAPPING[benchmark_mode_name][1] if benchmark_mode_name in MANAGED_HOST_PORT_MAPPING else MCP_LISTENER_PORT
            assert (
                isolated_application_instance.mcp_listener_controller.read_listener_details().listener_service_url
                == f"http://127.0.0.1:{host_port_record}/mcp"
            )
        if benchmark_mode_name not in PROBE_HOST_SCENARIOS and benchmark_mode_name not in PAIRED_HOST_PORT_MAPPING:
            assert "tests.support.probe" not in sys.modules
        return {"runtime": isolated_application_instance.application_runtime_context.application_runtime_identifier, "instance": host_instance_record, "loaded": [str(host_parameter_record) for host_parameter_record in loaded_module_paths], "root": str(project_root_path)}
    with isolated_application_instance.library_storage_manager.acquire_library_service_binding() as host_binding_record:
        host_before_record = await asyncio.to_thread(host_binding_record.active_library_services.read_probe_record)
    operation_result_record = {"runtime": isolated_application_instance.application_runtime_context.application_runtime_identifier, "instance": host_instance_record, "before": host_before_record.model_dump(by_alias=True)}
    if benchmark_mode_name == "controlled":
        host_entered_record, host_release_record = threading.Event(), threading.Event()

        def wait_process_pause():
            """Wait process pause.
            """
            host_entered_record.set()
            assert host_release_record.wait(10)

        def write_probe_request():
            """Write a controlled probe value during application shutdown."""
            with isolated_application_instance.library_storage_manager.acquire_library_service_binding() as active_storage_binding:
                assert active_storage_binding.library_instance_identifier == host_instance_record
                return active_storage_binding.active_library_services.update_probe_record("controlled", host_before_record.probe_record_row_version, before_commit_callback=wait_process_pause)

        host_writing_task = asyncio.create_task(asyncio.to_thread(write_probe_request))
        try:
            assert await asyncio.to_thread(host_entered_record.wait, 5)
            host_closing_task = asyncio.create_task(isolated_application_instance.close_application_lifecycle())
            await asyncio.sleep(0)
            assert isolated_application_instance.library_storage_manager.library_lifecycle_status == "closing" and not host_closing_task.done()
            try:
                with isolated_application_instance.library_storage_manager.acquire_library_service_binding():
                    raise AssertionError("Late lease accepted")
            except AstroPhotoError as handled_exception_value:
                assert handled_exception_value.application_error_code == ApplicationErrorCode.STORAGE_NOT_OPEN
            operation_result_record["blocked_until_release"] = True
        finally:
            host_release_record.set()
        operation_result_record["commit"] = (await host_writing_task).model_dump(by_alias=True)
        await host_closing_task
        assert isolated_application_instance.library_storage_manager.library_lifecycle_status == "closed"
        with FileLock(project_root_path.with_name(".astrophoto.lock"), timeout=0):
            operation_result_record["lock_reacquired_in_process"] = True
    elif benchmark_mode_name == "native":
        with isolated_application_instance.library_storage_manager.acquire_library_service_binding() as host_current_record:
            operation_result_record["commit"] = (await asyncio.to_thread(host_current_record.active_library_services.update_probe_record, "native", 2)).model_dump(by_alias=True)
    return operation_result_record


def inspect_status_window(project_root_path, status_window_evidence, benchmark_mode_name):
    """Verify host readiness and library identity during the observation window.

    Args:
        project_root_path: Isolated project directory hosting the observation window.
        status_window_evidence: Shared evidence mapping written for the launcher.
        benchmark_mode_name: Lifecycle scenario governing the observation window.
    """
    from server import PromptServer
    from tests.support.postgres import open_postgres_connection

    from astrophoto.core.filesystem.operations import write_atomic_json
    from astrophoto.host.extension import _HOST_APPLICATION_KEY

    loopback_server_instance = PromptServer.instance
    is_status_window_probe = benchmark_mode_name in PROBE_HOST_SCENARIOS
    status_window_seconds = 0 if benchmark_mode_name == "status" else 600
    try:
        with open_postgres_connection(project_root_path) as postgres_connection_recorded_object:
            status_window_identity = postgres_connection_recorded_object.execute("SELECT library_instance_id FROM storage_identity WHERE library_identity_id=1").fetchone()[0]
        status_window_manifest = json.loads((project_root_path / "database/identity.json").read_text(encoding="utf-8"))
        assert status_window_identity == status_window_manifest["instance_id"] == status_window_evidence["instance"]
        postgres_connection_object = http.client.HTTPConnection(*HTTP_LISTENER_ADDRESS, timeout=5)
        try:
            postgres_connection_object.request("GET", "/api/astrophoto/v1/status", headers={"X-AstroPhoto-Local": "1"})
            http_response_payload = postgres_connection_object.getresponse()
            serialized_payload_data = json.loads(http_response_payload.read())
            assert http_response_payload.status == 200 and serialized_payload_data["request_id"] == http_response_payload.getheader("X-Request-ID")
        finally:
            postgres_connection_object.close()
        assert serialized_payload_data["status"] == "ready" and serialized_payload_data["runtime_id"] == status_window_evidence["runtime"]
        assert serialized_payload_data["storage"] == {"status": "ready", "instance_id": status_window_identity}
        assert serialized_payload_data["mcp"] == {"status": "running" if is_status_window_probe else "stopped"}
        assert serialized_payload_data["capabilities"] == ({} if is_status_window_probe else {lookup_key_name: {"available": True} for lookup_key_name in ("equipment", "equipment_setups")})
        if is_status_window_probe:
            status_window_headers = {"X-AstroPhoto-Local": "1", "X-AstroPhoto-Runtime-ID": serialized_payload_data["runtime_id"], "X-AstroPhoto-Instance-ID": status_window_identity}
            postgres_connection_object = http.client.HTTPConnection(*HTTP_LISTENER_ADDRESS, timeout=5)
            try:
                postgres_connection_object.request("GET", "/api/astrophoto/v1/test/probe", headers=status_window_headers)
                http_response_payload = postgres_connection_object.getresponse()
                persisted_probe_record = json.loads(http_response_payload.read())
                assert http_response_payload.status == 200 and persisted_probe_record["value"] == "before" and persisted_probe_record["row_version"] == 1
            finally:
                postgres_connection_object.close()
            status_window_evidence.update(mcp_url=MCP_LISTENER_URL, initial=persisted_probe_record)
        status_window_evidence.update(
            origin=f"http://{HTTP_LISTENER_ADDRESS[0]}:{HTTP_LISTENER_ADDRESS[1]}", database_id=status_window_identity, manifest_id=status_window_manifest["instance_id"], response=serialized_payload_data
        )
        if benchmark_mode_name == "joint":
            from tests.support.host.joint import verify_staged_assets

            status_window_evidence.update(
                pid=os.getpid(),
                assets=verify_staged_assets(project_root_path.parent),
            )
        write_atomic_json(project_root_path.parent / "ready.json", status_window_evidence, should_replace_destination=False)
        phase_end_timestamp = time.monotonic() + status_window_seconds
        while time.monotonic() < phase_end_timestamp and not (project_root_path.parent / "CLOSE").exists():
            time.sleep(0.25)
    finally:
        asyncio.run_coroutine_threadsafe(
            loopback_server_instance.app[_HOST_APPLICATION_KEY].close_application_lifecycle(),
            loopback_server_instance.loop,
        ).result(timeout=15)


def verify_listener_lifecycle(declared_listener_blocker, declared_listener_evidence):
    """Verify listener startup, retry, protocol discovery, and shutdown.

    Args:
        declared_listener_blocker: Socket intentionally occupying the MCP listener port.
        declared_listener_evidence: Shared evidence mapping receiving listener observations.
    """
    from server import PromptServer

    from astrophoto.host.extension import _HOST_APPLICATION_KEY

    loopback_server_instance = PromptServer.instance
    isolated_application_instance = loopback_server_instance.app[_HOST_APPLICATION_KEY]

    def send_listener_request(artifact_file_path, is_declared_retry_record=False):
        """Send one request to the isolated listener control endpoint.

        Args:
            artifact_file_path: Listener control path appended to the HTTP API prefix.
            is_declared_retry_record: Whether to POST an empty body for listener retry.

        Returns:
            Decoded JSON response from the listener control route.
        """
        postgres_connection_object = http.client.HTTPConnection(*HTTP_LISTENER_ADDRESS, timeout=20)
        listener_request_headers = {"X-AstroPhoto-Local": "1"}
        if artifact_file_path != "/status":
            listener_request_headers["X-AstroPhoto-Runtime-ID"] = declared_listener_evidence["runtime"]
        if is_declared_retry_record:
            listener_request_headers.update({"Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"})
        try:
            postgres_connection_object.request("POST" if is_declared_retry_record else "GET", "/api/astrophoto/v1" + artifact_file_path, body=b"{}" if is_declared_retry_record else None, headers=listener_request_headers)
            http_response_payload = postgres_connection_object.getresponse()
            assert http_response_payload.status == 200
            return json.loads(http_response_payload.read())
        finally:
            postgres_connection_object.close()

    async def verify_protocol_discovery(declared_discover_url):
        """Verify public MCP tool, category, guide, and skill discovery.

        Args:
            declared_discover_url: Loopback MCP endpoint URL exposed by the listener.

        Returns:
            Public discovery summary returned to the listener evidence mapping.
        """
        from fastmcp import Client
        from fastmcp.skills import SkillsClientExtension

        async with Client(declared_discover_url, extensions=[SkillsClientExtension()]) as protocol_client_session:
            discover_tools_record = sorted(discover_tool_record.name for discover_tool_record in await protocol_client_session.list_tools())
            assert discover_tools_record == ["call_tool", "list_category_tools", "list_tool_categories", "usage_guide"]
            discover_guide_record = await protocol_client_session.call_tool("usage_guide", {})
            assert "list_tool_categories" in discover_guide_record.content[0].text
            discover_categories_record = (await protocol_client_session.call_tool("list_tool_categories", {})).structured_content
            assert [recorded_entry_measurement["name"] for recorded_entry_measurement in discover_categories_record["categories"]] == ["equipment"]
            discover_uri_record = "skill://astrophoto-management/SKILL.md"
            assert [discover_skill_record.uri for discover_skill_record in await protocol_client_session.list_skills()] == [discover_uri_record]
            assert "list_category_tools" in (await protocol_client_session.read_resource(discover_uri_record))[0].text
            return {"tools": discover_tools_record, "categories": discover_categories_record["categories"], "guide_available": True, "skill_uri": discover_uri_record}

    try:
        is_operation_failure_state = send_listener_request("/status")
        listener_details_record = send_listener_request("/mcp")
        assert is_operation_failure_state["mcp"]["reason_code"] == "port_in_use" and is_operation_failure_state["storage"]["status"] == "ready"
        assert listener_details_record["url"] is None and listener_details_record["error"]["code"] == "PORT_IN_USE"
        declared_listener_blocker.close()
        listener_receipt_record = send_listener_request("/mcp/retry", True)
        listener_current_record = send_listener_request("/mcp")
        assert listener_receipt_record["mcp"] == {"status": "running"} and listener_current_record["url"] == MCP_LISTENER_URL
        listener_discovery_record = asyncio.run_coroutine_threadsafe(verify_protocol_discovery(listener_current_record["url"]), loopback_server_instance.loop).result(timeout=20)
        declared_listener_evidence.update(conflict=listener_details_record, retry=listener_receipt_record, details=listener_current_record, **listener_discovery_record)
    finally:
        declared_listener_blocker.close()
        asyncio.run_coroutine_threadsafe(
            isolated_application_instance.close_application_lifecycle(),
            loopback_server_instance.loop,
        ).result(timeout=15)
    validate_loopback_port_available(("127.0.0.1", MCP_LISTENER_PORT))
    declared_listener_evidence["listener_after_close"] = (
        isolated_application_instance.mcp_listener_controller.read_listener_summary().listener_lifecycle_status
    )


def run_child_verifier(benchmark_mode_name):
    """Run the isolated child host and collect lifecycle evidence.

    Args:
        benchmark_mode_name: Lifecycle scenario executed by this child process.
    """
    project_root_path = Path(os.environ["ASTROPHOTO_DATA_HOME"])
    host_base_directory = project_root_path.parent / "host"
    assert project_root_path.parent.parent == END_TO_END_ARTIFACT_ROOT and project_root_path.name == ".astrophoto"
    assert list((host_base_directory / "custom_nodes").iterdir()) == [host_base_directory / "custom_nodes/isolated"]
    assert not (COMFYUI_HOST_ROOT_PATH / "extra_model_paths.yaml").exists()
    child_address_record = ("127.0.0.1", MANAGED_HOST_PORT_MAPPING[benchmark_mode_name][0]) if benchmark_mode_name in MANAGED_HOST_PORT_MAPPING else HTTP_LISTENER_ADDRESS
    validate_loopback_port_available(child_address_record)
    if benchmark_mode_name == "listener":
        child_blocker_record = socket.socket()
        child_blocker_record.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        child_blocker_record.bind(("127.0.0.1", MCP_LISTENER_PORT))
        child_blocker_record.listen()
    sys.path[:0] = [str(COMFYUI_HOST_ROOT_PATH), str(REPOSITORY_ROOT_PATH / "src"), str(REPOSITORY_ROOT_PATH)]
    sys.argv = [
        str(COMFYUI_HOST_ROOT_PATH / "main.py"),
        "--base-directory",
        str(host_base_directory),
        "--listen",
        child_address_record[0],
        "--port",
        str(child_address_record[1]),
        "--cpu",
        "--disable-auto-launch",
        "--disable-all-custom-nodes",
        "--whitelist-custom-nodes",
        "isolated",
        "--offline",
        "--disable-assets",
    ]
    child_evidence_record = {}

    def watch_lifecycle_file():
        """Observe the isolated host until the requested lifecycle transition."""
        try:
            for _ in range(140):
                time.sleep(0.4)
                postgres_connection_object = http.client.HTTPConnection(*child_address_record, timeout=2)
                try:
                    postgres_connection_object.request("GET", "/system_stats")
                    child_evidence_record["http"] = postgres_connection_object.getresponse().status
                    break
                except OSError:
                    continue
                finally:
                    postgres_connection_object.close()
            assert child_evidence_record.get("http") == 200
            from server import PromptServer

            watch_future_record = asyncio.run_coroutine_threadsafe(inspect_host_lifecycle(benchmark_mode_name, project_root_path), PromptServer.instance.loop)
            child_evidence_record.update(watch_future_record.result(timeout=20))
            if benchmark_mode_name in WINDOW_HOST_SCENARIOS:
                inspect_status_window(project_root_path, child_evidence_record, benchmark_mode_name)
            elif benchmark_mode_name == "listener":
                verify_listener_lifecycle(child_blocker_record, child_evidence_record)
            elif benchmark_mode_name in MANAGED_HOST_PORT_MAPPING:
                from astrophoto.core.filesystem.operations import write_atomic_json
                from astrophoto.host.extension import _HOST_APPLICATION_KEY

                benchmark_run_directory = project_root_path.parent
                loopback_server_instance = PromptServer.instance
                isolated_application_instance = loopback_server_instance.app[_HOST_APPLICATION_KEY]
                child_evidence_record.update(pid=os.getpid(), ports=MANAGED_HOST_PORT_MAPPING[benchmark_mode_name])
                write_atomic_json(benchmark_run_directory / f"{benchmark_mode_name}-ready.json", child_evidence_record, should_replace_destination=False)
                watch_deadline_record = time.monotonic() + 180
                while not (benchmark_run_directory / f"{benchmark_mode_name}-stop").exists():
                    if time.monotonic() >= watch_deadline_record:
                        raise TimeoutError("Isolation window expired")
                    time.sleep(0.1)
                if benchmark_mode_name == "pair-a":
                    child_evidence_record["drain"] = asyncio.run_coroutine_threadsafe(inspect_host_lifecycle("controlled", project_root_path), loopback_server_instance.loop).result(timeout=25)
                elif benchmark_mode_name == "pair-reopen" or benchmark_mode_name in EQUIPMENT_HOST_SCENARIOS or benchmark_mode_name in MEDIA_IMPORT_HOST_SCENARIOS:
                    asyncio.run_coroutine_threadsafe(
                        isolated_application_instance.close_application_lifecycle(),
                        loopback_server_instance.loop,
                    ).result(timeout=20)
                child_evidence_record["exit_requested"] = True
        finally:
            # Exercise main.py's own KeyboardInterrupt path without installing signal handlers.
            _thread.interrupt_main()
            time.sleep(0.25)
            try:
                socket.create_connection(child_address_record, timeout=1).close()
            except OSError:
                pass

    threading.Thread(target=watch_lifecycle_file, daemon=True).start()
    runpy.run_path(sys.argv[0], run_name="__main__")
    from server import PromptServer

    from astrophoto.host.extension import _HOST_APPLICATION_KEY

    child_evidence_record["after_main"] = (
        PromptServer.instance.app[
            _HOST_APPLICATION_KEY
        ].library_storage_manager.library_lifecycle_status
    )
    if benchmark_mode_name in MANAGED_HOST_PORT_MAPPING:
        assert child_evidence_record.get("exit_requested")
        child_evidence_record["listener_after_main"] = (
            PromptServer.instance.app[
                _HOST_APPLICATION_KEY
            ].mcp_listener_controller.read_listener_summary().listener_lifecycle_status
        )
        if benchmark_mode_name != "pair-b":
            assert child_evidence_record["after_main"] == "closed" and child_evidence_record["listener_after_main"] == "stopped"
    print(child_evidence_record, flush=True)
    assert "instance" in child_evidence_record
    if benchmark_mode_name == "listener":
        assert child_evidence_record.get("listener_after_close") == "stopped" and child_evidence_record["after_main"] == "closed"
    if benchmark_mode_name in WINDOW_HOST_SCENARIOS:
        assert "response" in child_evidence_record and child_evidence_record["after_main"] == "closed"
        assert (project_root_path.parent / "ready.json").is_file()
    (project_root_path.parent / f"{benchmark_mode_name}.json").write_text(json.dumps(child_evidence_record), encoding="utf-8")


def verify_host_lifecycle(benchmark_mode_name=None):
    """Verify the requested host lifecycle scenario using a separate process.

    Args:
        benchmark_mode_name: Optional lifecycle scenario to run instead of all built-in modes.
    """
    sys.path.insert(0, str(REPOSITORY_ROOT_PATH / "src"))
    from astrophoto.core.filesystem.paths import resolve_checked_path

    validate_loopback_port_available()
    if benchmark_mode_name in ("listener", *PROBE_HOST_SCENARIOS):
        validate_loopback_port_available(("127.0.0.1", MCP_LISTENER_PORT))
    benchmark_run_record = resolve_checked_path(END_TO_END_ARTIFACT_ROOT / f"{benchmark_mode_name or 'a04'}-{uuid4().hex[:10]}")
    print(benchmark_run_record, flush=True)
    benchmark_run_record.mkdir(parents=True)
    base_reference_record, child_process_environment = prepare_isolated_host_fixture(benchmark_run_record, benchmark_mode_name)
    operation_result_records = []
    benchmark_scenario_modes = (benchmark_mode_name,) if benchmark_mode_name else ("controlled", "native", "reopen")
    for benchmark_mode_name in benchmark_scenario_modes:
        with (benchmark_run_record / f"{benchmark_mode_name}.log").open("wb") as host_log_stream:
            subprocess.run(
                build_lifecycle_child_command(benchmark_mode_name),
                cwd=base_reference_record,
                env=child_process_environment,
                stdout=host_log_stream,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=700 if benchmark_mode_name in ("window", *PROBE_HOST_SCENARIOS) else 100,
            )
        validate_loopback_port_available()
        if benchmark_mode_name in PROBE_HOST_SCENARIOS:
            validate_loopback_port_available(("127.0.0.1", MCP_LISTENER_PORT))
        with FileLock(benchmark_run_record / ".astrophoto.lock", timeout=0):
            operation_result_record = json.loads((benchmark_run_record / f"{benchmark_mode_name}.json").read_text(encoding="utf-8"))
        print(benchmark_mode_name, operation_result_record, flush=True)
        operation_result_records.append(operation_result_record)
    if len(operation_result_records) == 1:
        return
    first_operation_result, second_operation_result, last_operation_result = operation_result_records
    assert len({recorded_operation_result["runtime"] for recorded_operation_result in operation_result_records}) == 3
    assert len({recorded_operation_result["instance"] for recorded_operation_result in operation_result_records}) == 1
    assert first_operation_result["after_main"] == "closed"
    assert first_operation_result["commit"] == second_operation_result["before"] == {"value": "controlled", "row_version": 2}
    assert second_operation_result["commit"] == last_operation_result["before"] == {"value": "native", "row_version": 3}


if __name__ == "__main__":
    if len(sys.argv) == 1:
        verify_host_lifecycle()
    elif len(sys.argv) == 2 and sys.argv[1] in (
        *WINDOW_HOST_SCENARIOS,
        "listener",
    ):
        verify_host_lifecycle(sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[1] == "--child":
        run_child_verifier(sys.argv[2])
    else:
        raise SystemExit("Expected status, window, listener, probe, joint or no arguments")
