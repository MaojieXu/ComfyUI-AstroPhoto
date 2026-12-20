"""Real MCP management-operation coverage across equipment, organization and media."""

from __future__ import annotations

import asyncio
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.io import fits
from fastmcp import Client

from benchmark.support.async_bridge import AsyncBridge
from benchmark.support.runtime import application
from benchmark.support.scenario import Scenario, ScenarioContext


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _sources(root: Path) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True)
    paths = []
    for index in range(2):
        path = root / f"frame_{index}.fits"
        fits.writeto(path, np.full((64, 64), 500 + index, dtype=np.uint16), overwrite=True)
        paths.append(path)
    return paths


async def _call(client: Client, name: str, arguments: dict) -> dict:
    try:
        result = await client.call_tool("call_tool", {"name": name, "arguments": arguments})
    except Exception as exc:
        raise AssertionError((name, arguments, exc)) from exc
    if result.is_error:
        raise AssertionError((name, result.structured_content, [getattr(item, "text", "") for item in result.content]))
    value = result.structured_content
    if not isinstance(value, dict):
        raise AssertionError((name, type(value), value))
    return value


async def _expect_error(client: Client, name: str, arguments: dict) -> None:
    try:
        result = await client.call_tool("call_tool", {"name": name, "arguments": arguments})
    except Exception:
        return
    if not result.is_error:
        raise AssertionError(f"{name} unexpectedly succeeded")


async def _poll_operation(client: Client, operation_id: int) -> dict:
    deadline = time.monotonic() + 30
    while True:
        value = await _call(client, "asset_operation_get", {"operation_id": operation_id, "limit": 100})
        if value["status"] not in ("queued", "running"):
            return value
        if time.monotonic() > deadline:
            raise TimeoutError(f"MCP operation {operation_id} did not finish")
        await asyncio.sleep(0.003)


async def _exercise(
    client: Client,
    sources: list[Path],
    replacement: Path,
    managed_files,
    export_dir: Path,
    index: int,
    phases: dict[str, float],
) -> dict[str, float]:
    started = time.perf_counter()
    camera = await _call(
        client,
        "equipment_create",
        {"name": f"MCP Camera {index}", "product_name": "ASI", "equipment_type": "camera"},
    )
    filter_device = await _call(
        client,
        "equipment_create",
        {"name": f"MCP Filter {index}", "product_name": "7nm", "equipment_type": "filter"},
    )
    optics = await _call(
        client,
        "equipment_create",
        {"name": f"MCP Optics {index}", "product_name": "80", "equipment_type": "primary_optics"},
    )
    camera = await _call(
        client,
        "equipment_update",
        {"id": camera["id"], "expected_version": camera["row_version"], "notes": "mcp benchmark"},
    )
    await _call(client, "equipment_get", {"id": camera["id"]})
    await _call(client, "equipment_usage", {"id": camera["id"], "limit": 50})
    await _call(client, "equipment_deletion_impact", {"id": camera["id"]})
    setup = await _call(
        client,
        "equipment_setup_create",
        {
            "name": f"MCP Setup {index}",
            "camera_id": camera["id"],
            "primary_optics_id": optics["id"],
            "filter_ids": [filter_device["id"]],
        },
    )
    await _call(client, "equipment_setup_list", {"limit": 50})
    await _call(client, "equipment_setup_get", {"id": setup["id"]})
    setup = await _call(
        client,
        "equipment_setup_update",
        {"id": setup["id"], "expected_version": setup["row_version"], "notes": "mcp benchmark"},
    )
    await _call(client, "equipment_setup_usage", {"id": setup["id"], "limit": 50})
    await _call(client, "equipment_setup_deletion_impact", {"id": setup["id"]})
    setup_impact = await _call(client, "equipment_setup_deletion_impact", {"id": setup["id"]})
    await _call(
        client,
        "equipment_setup_delete",
        {
            "id": setup["id"],
            "expected_version": setup_impact["row_version"],
            "confirmation": setup_impact["confirmation"],
        },
    )
    for device in (filter_device, optics, camera):
        impact = await _call(client, "equipment_deletion_impact", {"id": device["id"]})
        await _call(
            client,
            "equipment_delete",
            {
                "id": device["id"],
                "expected_version": impact["row_version"],
                "confirmation": impact["confirmation"],
            },
        )
    phases["catalog_ms"] = (time.perf_counter() - started) * 1000

    org_started = time.perf_counter()
    project = await _call(client, "project_create", {"name": f"MCP Project {index}"})
    await _call(client, "project_list", {"limit": 50})
    await _call(client, "project_get", {"target": project["id"]})
    project = await _call(
        client,
        "project_update",
        {"project_id": project["id"], "expected_version": project["row_version"], "notes": "mcp"},
    )
    folder = await _call(
        client,
        "project_folder_create",
        {
            "project_id": project["id"],
            "expected_version": project["row_version"],
            "parent_id": project["root_folder_id"],
            "name": "MCP Folder",
        },
    )
    folder = await _call(
        client,
        "project_folder_update",
        {
            "project_id": project["id"],
            "folder_id": folder["folder_id"],
            "expected_version": folder["row_version"],
            "name": "MCP Folder Renamed",
        },
    )
    phases["organization_ms"] = (time.perf_counter() - org_started) * 1000

    media_started = time.perf_counter()
    await _call(client, "media_capabilities", {})
    plan = await _call(
        client,
        "asset_import_preview",
        {
            "media_type": "sequence",
            "paths": [str(path) for path in sources],
            "name": f"MCP Asset {index}",
        },
    )
    assert plan["allowed"], plan
    await _call(client, "asset_import_plan", {"preview_id": plan["preview_id"], "limit": 50})
    accepted = await _call(client, "asset_import_commit", {"preview_id": plan["preview_id"]})
    receipt = await _poll_operation(client, accepted["operation_id"])
    assert receipt["status"] == "completed", receipt
    await _expect_error(
        client,
        "asset_import_retry",
        {
            "operation_id": accepted["operation_id"],
            "unit_indices": [0],
            "idempotency_key": f"mcp-retry-{index}",
        },
    )
    await _call(client, "asset_operation_list", {"limit": 50})
    await _call(client, "asset_operation_lookup", {"preview_id": plan["preview_id"]})
    phases["import_ms"] = (time.perf_counter() - media_started) * 1000

    asset_started = time.perf_counter()
    asset_id = receipt["created"][0]["asset_id"]
    detail = await _call(client, "asset_get", {"asset_id": asset_id})
    files = await _call(
        client,
        "asset_files",
        {"asset_id": asset_id, "expected_version": detail["row_version"], "limit": 50},
    )
    await _call(client, "asset_resolve_files", {"asset_id": asset_id})
    file_id = files["items"][0]["file_id"]
    detail = await _call(
        client,
        "asset_update",
        {"asset_id": asset_id, "expected_version": detail["row_version"], "notes": "mcp benchmark"},
    )
    await _call(
        client,
        "asset_set_frame_excluded",
        {
            "asset_id": asset_id,
            "file_id": file_id,
            "expected_version": detail["row_version"],
            "excluded": True,
        },
    )
    detail = await _call(client, "asset_get", {"asset_id": asset_id})
    added = await _call(
        client,
        "project_add_assets",
        {
            "project_id": project["id"],
            "folder_id": folder["folder_id"],
            "expected_version": folder["row_version"],
            "asset_ids": [asset_id],
        },
    )
    await _call(client, "asset_references", {"asset_id": asset_id, "relation": "project"})
    removed = await _call(
        client,
        "project_remove_asset",
        {
            "project_id": project["id"],
            "folder_id": folder["folder_id"],
            "asset_id": asset_id,
            "expected_version": added["row_version"],
        },
    )
    deleted_folder = await _call(
        client,
        "project_folder_delete",
        {
            "project_id": project["id"],
            "folder_id": folder["folder_id"],
            "expected_version": removed["row_version"],
            "confirmed": True,
        },
    )
    await _call(
        client,
        "project_delete",
        {"project_id": project["id"], "expected_version": deleted_folder["row_version"], "confirmed": True},
    )
    phases["asset_ms"] = (time.perf_counter() - asset_started) * 1000

    cleanup_started = time.perf_counter()
    export_dir.mkdir(parents=True, exist_ok=True)
    destination = await _call(client, "asset_export_destination", {"directory": str(export_dir)})
    export_op = await _call(
        client,
        "asset_export",
        {
            "asset_id": asset_id,
            "expected_version": detail["row_version"],
            "destination": destination["destination"],
            "idempotency_key": f"mcp-export-{index}",
        },
    )
    export_receipt = await _poll_operation(client, export_op["operation_id"])
    assert export_receipt["status"] == "completed", export_receipt
    verify_destination = await _call(client, "asset_export_destination", {"directory": str(export_dir)})
    await _call(
        client,
        "asset_export_verify",
        {"operation_id": export_op["operation_id"], "destination": verify_destination["destination"]},
    )
    await _call(client, "asset_operation_cancel", {"operation_id": export_op["operation_id"]})
    frame_impact = await _call(client, "asset_frame_deletion_impact", {"asset_id": asset_id, "file_id": file_id})
    assert frame_impact["allowed"], frame_impact
    frame_delete = await _call(
        client,
        "asset_delete_frame",
        {
            "asset_id": asset_id,
            "file_id": file_id,
            "expected_version": frame_impact["row_version"],
            "confirmation": frame_impact["confirmation"],
            "idempotency_key": f"mcp-delete-frame-{index}",
        },
    )
    assert (await _poll_operation(client, frame_delete["operation_id"]))["status"] == "completed"
    remaining = await _call(client, "asset_get", {"asset_id": asset_id})
    remaining_files = await _call(
        client,
        "asset_files",
        {"asset_id": asset_id, "expected_version": remaining["row_version"], "limit": 50},
    )
    missing = remaining_files["items"][0]
    relative = managed_files.asset_relative_key("sequence", remaining["name"], missing["stored_filename"])
    managed_files.managed_path(relative).unlink()
    repair_preview = await _call(
        client,
        "asset_repair",
        {
            "asset_id": asset_id,
            "file_id": missing["file_id"],
            "expected_version": remaining["row_version"],
            "source": {"kind": "host_paths", "paths": [str(replacement)]},
            "idempotency_key": f"mcp-repair-{index}",
        },
    )
    assert repair_preview["confirmation"], repair_preview
    asset_impact = await _call(client, "asset_deletion_impact", {"asset_id": asset_id})
    assert asset_impact["allowed"], asset_impact
    asset_delete = await _call(
        client,
        "asset_delete",
        {
            "asset_id": asset_id,
            "expected_version": asset_impact["row_version"],
            "confirmation": asset_impact["confirmation"],
            "idempotency_key": f"mcp-delete-asset-{index}",
        },
    )
    assert (await _poll_operation(client, asset_delete["operation_id"]))["status"] == "completed"
    phases["cleanup_ms"] = (time.perf_counter() - cleanup_started) * 1000
    return phases


def _validate_phases(result: dict[str, float]) -> None:
    for key in ("catalog_ms", "organization_ms", "import_ms", "asset_ms", "cleanup_ms"):
        assert key in result and result[key] >= 0, (key, result)


def run(context: ScenarioContext) -> None:
    artifact_root = (Path(__file__).resolve().parents[2] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    for index in range(context.warmup + context.runs):
        with tempfile.TemporaryDirectory(prefix="mcp-management-", dir=artifact_root) as temporary:
            root = Path(temporary)
            sources = _sources(root / "sources")
            replacement = root / "replacement.fits"
            fits.writeto(replacement, np.full((64, 64), 900, dtype=np.uint16), overwrite=True)
            bridge = AsyncBridge()
            manager = application(root / "data", listener=True)
            app = bridge.run(manager.__aenter__())
            assert app.listener is not None and app.listener.details().url is not None
            client_manager = Client(app.listener.details().url)
            client = bridge.run(client_manager.__aenter__())
            try:
                with app.storage.acquire() as binding:
                    database = binding.services.media.database
                    managed_files = binding.services.media.files
                trial = context.trial(
                    "mcp-management",
                    index,
                    warmup=index < context.warmup,
                    load={"sequence_files": len(sources), "operations": "equipment+organization+media"},
                    database=database,
                )
                phases: dict[str, float] = {}

                def operation():
                    with _scope(trial):
                        return bridge.run(_exercise(client, sources, replacement, managed_files, root / "export", index, phases))

                trial.measure(
                    operation,
                    validate=_validate_phases,
                    check="MCP catalog, organization, media, export and deletion operations complete",
                    metrics=phases,
                )
            finally:
                bridge.run(client_manager.__aexit__(None, None, None))
                bridge.run(manager.__aexit__(None, None, None))
                bridge.close()


SCENARIOS = (
    Scenario(
        id="mcp.management",
        layer="mcp",
        business="management_operations",
        title="MCP equipment, setup, organization and media management",
        description="Real Streamable HTTP MCP writes for equipment/setup/project, import, export and deletion.",
        owner="benchmark/mcp",
        entry="benchmark/mcp/management.py",
        runner=run,
        scales={"smoke": {}, "standard": {}},
        tags=("mcp", "management", "equipment", "organization", "media"),
    ),
)
