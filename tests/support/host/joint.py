"""Batch 2 helpers. Only use against a currently running isolated joint window."""

import argparse
import asyncio
import hashlib
import http.client
import json
import re
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tests.support.host.environment import (
    END_TO_END_ARTIFACT_ROOT,
    HTTP_LISTENER_PORT,
    MCP_LISTENER_PORT,
    MCP_LISTENER_URL,
    REPOSITORY_ROOT_PATH,
)
from tests.support.host.environment import LOOPBACK_HOST_ADDRESS as LOOPBACK_HOST_ADDRESS
from tests.support.postgres import open_postgres_connection

STAGED_WEB_DIRECTORY = Path("host/custom_nodes/isolated/web")
STAGED_ASSET_FILES = ("main.js", "assets/main.css")
EXTENSION_ROUTE_PREFIX = "/extensions/isolated/"


def stage_frontend_assets(frontend_source_root: Path, joint_run_root: Path) -> None:
    """Snapshot the two Vite outputs, never the whole shared build directory.

    Args:
        frontend_source_root: Directory containing the built frontend outputs.
        joint_run_root: Isolated host run directory receiving staged assets.
    """
    from astrophoto.core.filesystem.paths import resolve_checked_path

    resolved_asset_input_paths = [
        resolve_checked_path(frontend_source_root / staged_asset_name)
        for staged_asset_name in STAGED_ASSET_FILES
    ]
    for resolved_asset_path in resolved_asset_input_paths:
        if not resolved_asset_path.is_file() or not resolved_asset_path.stat().st_size:
            raise ValueError(
                f"Missing or empty isolated frontend asset: {resolved_asset_path}"
            )
    staged_web_directory = resolve_checked_path(
        joint_run_root / STAGED_WEB_DIRECTORY
    )
    (staged_web_directory / "assets").mkdir(parents=True)
    staged_asset_hashes = {}
    for staged_asset_name, resolved_asset_path in zip(
        STAGED_ASSET_FILES,
        resolved_asset_input_paths,
        strict=True,
    ):
        staged_asset_bytes = resolved_asset_path.read_bytes()
        (staged_web_directory / staged_asset_name).write_bytes(staged_asset_bytes)
        staged_asset_hashes[staged_asset_name] = hashlib.sha256(
            staged_asset_bytes
        ).hexdigest()
    for staged_asset_name, resolved_asset_path in zip(
        STAGED_ASSET_FILES,
        resolved_asset_input_paths,
        strict=True,
    ):
        if (
            not resolved_asset_path.stat().st_size
            or hashlib.sha256(resolved_asset_path.read_bytes()).hexdigest()
            != staged_asset_hashes[staged_asset_name]
        ):
            raise RuntimeError("Frontend build changed while staging")
    (joint_run_root / "build.json").write_text(
        json.dumps(staged_asset_hashes),
        encoding="utf-8",
    )


def _fetch_http_response_bytes(
    request_url_path: str,
    request_header_mapping: dict[str, str] | None = None,
) -> bytes:
    """Fetch one local HTTP response body or reject a non-success status.

    Args:
        request_url_path: Absolute HTTP path requested from the isolated host.
        request_header_mapping: Optional headers sent with the request.
    """
    with closing(
        http.client.HTTPConnection(
            LOOPBACK_HOST_ADDRESS,
            HTTP_LISTENER_PORT,
            timeout=5,
        )
    ) as loopback_http_connection:
        loopback_http_connection.request(
            "GET",
            request_url_path,
            headers=request_header_mapping or {},
        )
        loopback_http_response = loopback_http_connection.getresponse()
        if loopback_http_response.status != 200:
            raise RuntimeError(
                f"Unexpected HTTP {loopback_http_response.status} for {request_url_path}"
            )
        return loopback_http_response.read()


def verify_staged_assets(joint_run_root: Path) -> dict:
    """Verify the isolated host serves exactly the staged extension assets.

    Args:
        joint_run_root: Isolated host run directory holding staged asset hashes.
    """
    expected_asset_hashes = json.loads(
        (joint_run_root / "build.json").read_text(encoding="utf-8")
    )
    registered_extension_paths = [
        registered_extension_path
        for registered_extension_path in json.loads(
            _fetch_http_response_bytes("/api/extensions")
        )
        if registered_extension_path.startswith(EXTENSION_ROUTE_PREFIX)
    ]
    if registered_extension_paths != [
        EXTENSION_ROUTE_PREFIX + "main.js"
    ]:
        raise RuntimeError("Unexpected isolated extension entry list")
    for staged_asset_name in STAGED_ASSET_FILES:
        served_asset_digest = hashlib.sha256(
            _fetch_http_response_bytes(
                EXTENSION_ROUTE_PREFIX + staged_asset_name
            )
        ).hexdigest()
        if served_asset_digest != expected_asset_hashes[staged_asset_name]:
            raise RuntimeError(
                f"Unexpected served content for {staged_asset_name}"
            )
    return {
        "entry": registered_extension_paths[0],
        "sha256": expected_asset_hashes,
    }


def validate_joint_target(joint_run_root: Path) -> dict:
    """Verify host ownership before starting the joint probe.

    Args:
        joint_run_root: Isolated host run directory selected by the caller.
    """
    import psutil

    from astrophoto.core.filesystem.paths import resolve_checked_path

    ready_state_payload = json.loads(
        resolve_checked_path(joint_run_root / "ready.json").read_bytes()
    )
    if (joint_run_root / "CLOSE").exists() or (
        joint_run_root / "joint.json"
    ).exists():
        raise RuntimeError("Window is closing or closed")
    if (
        Path(ready_state_payload["root"]) != joint_run_root / ".astrophoto"
        or ready_state_payload["mcp_url"] != MCP_LISTENER_URL
        or ready_state_payload["origin"]
        != f"http://{LOOPBACK_HOST_ADDRESS}:{HTTP_LISTENER_PORT}"
        or not ready_state_payload.get("assets")
    ):
        raise RuntimeError("Invalid joint handoff")
    listening_host_ports = {
        socket_connection_record.laddr.port
        for socket_connection_record in psutil.Process(
            ready_state_payload["pid"]
        ).net_connections(kind="tcp")
        if socket_connection_record.status == psutil.CONN_LISTEN
        and socket_connection_record.laddr.ip == LOOPBACK_HOST_ADDRESS
    }
    if not {HTTP_LISTENER_PORT, MCP_LISTENER_PORT}.issubset(listening_host_ports):
        raise RuntimeError("The isolated host no longer owns both ports")
    protocol_request_headers = {"X-AstroPhoto-Local": "1"}
    status_response_payload = json.loads(
        _fetch_http_response_bytes(
            "/api/astrophoto/v1/status",
            protocol_request_headers,
        )
    )
    if (
        status_response_payload["runtime_id"] != ready_state_payload["runtime"]
        or status_response_payload["storage"]["instance_id"]
        != ready_state_payload["instance"]
    ):
        raise RuntimeError("Target identity changed")
    protocol_request_headers["X-AstroPhoto-Runtime-ID"] = ready_state_payload[
        "runtime"
    ]
    listener_details_payload = json.loads(
        _fetch_http_response_bytes(
            "/api/astrophoto/v1/mcp",
            protocol_request_headers,
        )
    )
    if (
        listener_details_payload["status"] != "running"
        or listener_details_payload["url"] != MCP_LISTENER_URL
    ):
        raise RuntimeError("MCP listener unavailable")
    return ready_state_payload


async def run_joint_host_operation(
    joint_run_root: Path,
    host_action_name: str,
    declared_value_text: str | None,
    declared_expected_version: int | None,
) -> dict:
    """Exercise a joint host operation and inspect its persisted result.

    Args:
        joint_run_root: Isolated host run directory selected by the caller.
        host_action_name: Probe operation requested from the live host.
        declared_value_text: Optional value supplied to the probe update.
        declared_expected_version: Optional expected probe row version.
    """
    from fastmcp import Client
    from fastmcp.skills import SkillsClientExtension

    validated_target_payload = validate_joint_target(joint_run_root)
    joint_action_evidence = {
        "runtime": validated_target_payload["runtime"],
        "instance": validated_target_payload["instance"],
        "action": host_action_name,
    }
    async with Client(
        MCP_LISTENER_URL,
        extensions=[SkillsClientExtension()],
    ) as mcp_protocol_client:
        if host_action_name == "discover":
            usage_guide_tool_result = await mcp_protocol_client.call_tool(
                "usage_guide",
                {},
            )
            listed_tool_categories = (
                await mcp_protocol_client.call_tool(
                    "list_tool_categories",
                    {},
                )
            ).structured_content
            listed_public_tools = sorted(
                public_tool_record.name
                for public_tool_record in await mcp_protocol_client.list_tools()
            )
            if listed_public_tools != [
                "call_tool",
                "list_category_tools",
                "list_tool_categories",
                "usage_guide",
            ]:
                raise RuntimeError("Unexpected public tools")
            if "probe" not in usage_guide_tool_result.content[0].text or [
                category_tool_record["name"]
                for category_tool_record in listed_tool_categories["categories"]
            ] != ["probe"]:
                raise RuntimeError("Unexpected guide or category list")
            probe_category_catalog = (
                await mcp_protocol_client.call_tool(
                    "list_category_tools",
                    {"category": "probe"},
                )
            ).structured_content
            if sorted(
                catalog_tool_record["name"]
                for catalog_tool_record in probe_category_catalog["tools"]
            ) != ["probe_get", "probe_set"]:
                raise RuntimeError("Unexpected probe operations")
            management_skill_resource_uri = (
                "skill://astrophoto-management/SKILL.md"
            )
            if [
                listed_skill_reference.uri
                for listed_skill_reference in await mcp_protocol_client.list_skills()
            ] != [management_skill_resource_uri] or "list_category_tools" not in (
                await mcp_protocol_client.read_resource(
                    management_skill_resource_uri
                )
            )[0].text:
                raise RuntimeError("Missing management guide")
            joint_action_evidence.update(
                tools=listed_public_tools,
                categories=listed_tool_categories,
                catalog=probe_category_catalog,
                skill_uri=management_skill_resource_uri,
            )
        operation_call_payload = {"name": "probe_get"}
        if host_action_name == "set":
            operation_call_payload = {
                "name": "probe_set",
                "arguments": {
                    "value": declared_value_text,
                    "expected_version": declared_expected_version,
                },
            }
        tool_call_result = await mcp_protocol_client.call_tool(
            "call_tool",
            operation_call_payload,
            raise_on_error=False,
        )
        joint_action_evidence.update(
            request=operation_call_payload,
            is_error=tool_call_result.is_error,
            result=json.loads(tool_call_result.content[0].text),
        )
    with open_postgres_connection(
        joint_run_root / ".astrophoto"
    ) as postgres_connection_object:
        current_library_instance_identifier = postgres_connection_object.execute(
            "SELECT library_instance_id FROM storage_identity WHERE library_identity_id=1"
        ).fetchone()[0]
        if (
            current_library_instance_identifier
            != validated_target_payload["instance"]
        ):
            raise RuntimeError("Database identity changed")
        probe_database_row = postgres_connection_object.execute(
            "SELECT value,row_version FROM harness.probe WHERE id=1"
        ).fetchone()
        joint_action_evidence["database"] = {
            "value": probe_database_row[0],
            "row_version": probe_database_row[1],
        }
    return joint_action_evidence


def run_joint_cli():
    """Run the isolated host probe and report its evidence."""
    sys.path.insert(0, str(REPOSITORY_ROOT_PATH / "src"))
    from tests.support.probe import ProbeUpdateInput

    from astrophoto.core.filesystem.operations import write_atomic_json
    from astrophoto.core.filesystem.paths import resolve_checked_path

    command_argument_parser = argparse.ArgumentParser(description=__doc__)
    command_argument_parser.add_argument(
        "run",
        help="joint-<id> printed by verify_lifecycle.py joint",
    )
    command_argument_parser.add_argument(
        "action",
        choices=["discover", "get", "set", "close"],
    )
    command_argument_parser.add_argument("--value")
    command_argument_parser.add_argument("--expected-version", type=int)
    parsed_cli_arguments = command_argument_parser.parse_args()
    if not re.fullmatch(r"joint-[0-9a-f]{10}", parsed_cli_arguments.run):
        command_argument_parser.error(
            "Expected a joint run name, not a path"
        )
    joint_run_directory = resolve_checked_path(
        END_TO_END_ARTIFACT_ROOT / parsed_cli_arguments.run
    )
    if parsed_cli_arguments.action == "set":
        ProbeUpdateInput(
            value=parsed_cli_arguments.value,
            expected_version=parsed_cli_arguments.expected_version,
        )
    elif (
        parsed_cli_arguments.value is not None
        or parsed_cli_arguments.expected_version is not None
    ):
        command_argument_parser.error(
            "Only set accepts a value and expected version"
        )
    if parsed_cli_arguments.action == "close":
        if not (joint_run_directory / "ready.json").is_file() or (
            joint_run_directory / "joint.json"
        ).exists():
            command_argument_parser.error("No open window")
        (joint_run_directory / "CLOSE").touch(exist_ok=False)
        return
    joint_action_evidence = asyncio.run(
        run_joint_host_operation(
            joint_run_directory,
            parsed_cli_arguments.action,
            parsed_cli_arguments.value,
            parsed_cli_arguments.expected_version,
        )
    )
    write_atomic_json(
        joint_run_directory
        / f"{parsed_cli_arguments.action}-{uuid4().hex[:10]}.json",
        joint_action_evidence,
        should_replace_destination=False,
    )
    print(json.dumps(joint_action_evidence, ensure_ascii=False))
    if joint_action_evidence["is_error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    run_joint_cli()
