"""Real HTTP coverage for catalog, organization and media-management routes."""

from __future__ import annotations

import asyncio
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4

import numpy as np
from astropy.io import fits

from benchmark.support.async_bridge import AsyncBridge
from benchmark.support.runtime import application, http_client
from benchmark.support.scenario import Scenario, ScenarioContext
from astrophoto_new.api.router import BASE


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _validate_phases(result: dict[str, float]) -> None:
    for key in ("catalog_ms", "organization_ms", "import_ms", "asset_ms", "cleanup_ms"):
        assert key in result and result[key] >= 0, (key, result)


def _sources(root: Path) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True)
    paths = []
    for index in range(2):
        path = root / f"frame_{index}.fits"
        fits.writeto(path, np.full((64, 64), 100 + index, dtype=np.uint16), overwrite=True)
        paths.append(path)
    return paths


async def _request(client, headers, method: str, path: str, payload=None, expected=None, data=None, extra_headers=None):
    request_headers = {**headers, **(extra_headers or {})}
    async with client.request(method, BASE + path, headers=request_headers, json=payload, data=data) as response:
        raw = await response.read()
        status = response.status
    if expected is not None and status not in expected:
        raise AssertionError((method, path, status, raw[:500]))
    body = None
    if raw:
        import json

        body = json.loads(raw)
    return status, body, len(raw)


async def _poll_import(client, headers, operation_id: int) -> dict:
    deadline = time.monotonic() + 30
    while True:
        _status, body, _size = await _request(
            client,
            headers,
            "GET",
            f"/asset-imports/{operation_id}?limit=100",
            expected={200},
        )
        if body["status"] not in ("queued", "running"):
            return body
        if time.monotonic() > deadline:
            raise TimeoutError("HTTP import operation did not finish")
        await asyncio.sleep(0.003)


async def _poll_operation(client, headers, operation_id: int) -> dict:
    deadline = time.monotonic() + 30
    while True:
        _status, body, _size = await _request(
            client,
            headers,
            "GET",
            f"/storage/operations/{operation_id}",
            expected={200},
        )
        if body["status"] not in ("queued", "running"):
            return body
        if time.monotonic() > deadline:
            raise TimeoutError("HTTP management operation did not finish")
        await asyncio.sleep(0.003)


async def _exercise(
    client,
    headers,
    sources: list[Path],
    replacement: Path,
    managed_files,
    export_dir: Path,
    index: int,
    phases: dict[str, float],
):
    started = time.perf_counter()
    # Equipment and setup catalog write paths.
    _s, camera, _b = await _request(
        client,
        headers,
        "POST",
        "/equipment",
        {"name": f"HTTP Camera {index}", "product_name": "ASI", "equipment_type": "camera"},
        {201},
    )
    _s, filter_device, _b = await _request(
        client,
        headers,
        "POST",
        "/equipment",
        {"name": f"HTTP Filter {index}", "product_name": "7nm", "equipment_type": "filter"},
        {201},
    )
    _s, optics, _b = await _request(
        client,
        headers,
        "POST",
        "/equipment",
        {"name": f"HTTP Optics {index}", "product_name": "80", "equipment_type": "primary_optics"},
        {201},
    )
    await _request(client, headers, "GET", f"/equipment/{camera['id']}", expected={200})
    _s, camera, _b = await _request(
        client,
        headers,
        "PATCH",
        f"/equipment/{camera['id']}",
        {"expected_version": camera["row_version"], "notes": "http benchmark"},
        {200},
    )
    await _request(client, headers, "GET", f"/equipment/{camera['id']}/usage?limit=50", expected={200})
    await _request(client, headers, "GET", f"/equipment/{camera['id']}/deletion-impact", expected={200})
    _s, setup, _b = await _request(
        client,
        headers,
        "POST",
        "/equipment-setups",
        {
            "name": f"HTTP Setup {index}",
            "camera_id": camera["id"],
            "primary_optics_id": optics["id"],
            "filter_ids": [filter_device["id"]],
        },
        {200, 201},
    )
    await _request(client, headers, "GET", "/equipment-setups?limit=50", expected={200})
    await _request(client, headers, "GET", f"/equipment-setups/{setup['id']}", expected={200})
    _s, setup, _b = await _request(
        client,
        headers,
        "PATCH",
        f"/equipment-setups/{setup['id']}",
        {"expected_version": setup["row_version"], "notes": "http benchmark"},
        {200},
    )
    await _request(client, headers, "GET", f"/equipment-setups/{setup['id']}/usage?limit=50", expected={200})
    _status, setup_impact, _b = await _request(
        client,
        headers,
        "GET",
        f"/equipment-setups/{setup['id']}/deletion-impact",
        expected={200},
    )
    assert setup_impact["allowed"], setup_impact
    await _request(
        client,
        headers,
        "DELETE",
        f"/equipment-setups/{setup['id']}",
        {
            "expected_version": setup_impact["row_version"],
            "confirmation": setup_impact["confirmation"],
        },
        expected={204},
    )
    for device in (filter_device, optics, camera):
        _status, impact, _b = await _request(
            client,
            headers,
            "GET",
            f"/equipment/{device['id']}/deletion-impact",
            expected={200},
        )
        assert impact["allowed"], impact
        await _request(
            client,
            headers,
            "DELETE",
            f"/equipment/{device['id']}",
            {"expected_version": impact["row_version"], "confirmation": impact["confirmation"]},
            {204},
        )
    phases["catalog_ms"] = (time.perf_counter() - started) * 1000

    org_started = time.perf_counter()
    _s, project, _b = await _request(
        client,
        headers,
        "POST",
        "/projects",
        {"name": f"HTTP Project {index}"},
        {200, 201},
    )
    await _request(client, headers, "GET", "/projects?limit=50", expected={200})
    await _request(client, headers, "GET", f"/projects/{project['id']}", expected={200})
    _s, project, _b = await _request(
        client,
        headers,
        "PATCH",
        f"/projects/{project['id']}",
        {"expected_version": project["row_version"], "notes": "http benchmark"},
        {200},
    )
    _s, folder, _b = await _request(
        client,
        headers,
        "POST",
        f"/projects/{project['id']}/folders",
        {
            "expected_version": project["row_version"],
            "parent_id": project["root_folder_id"],
            "name": "HTTP Folder",
        },
        {200, 201},
    )
    _s, folder, _b = await _request(
        client,
        headers,
        "PATCH",
        f"/projects/{project['id']}/folders/{folder['folder_id']}",
        {"expected_version": folder["row_version"], "name": "HTTP Folder Renamed"},
        {200},
    )
    phases["organization_ms"] = (time.perf_counter() - org_started) * 1000

    # Capabilities, upload release, preview read/revoke and import commit/receipt.
    media_started = time.perf_counter()
    await _request(client, headers, "GET", "/media/capabilities", expected={200})
    upload_id = str(uuid4())
    await _request(
        client,
        headers,
        "PUT",
        f"/asset-uploads/{upload_id}",
        data=sources[0].read_bytes(),
        expected={201},
        extra_headers={"Content-Type": "application/octet-stream"},
    )
    await _request(
        client,
        headers,
        "POST",
        "/asset-uploads/release",
        {"upload_ids": [upload_id]},
        expected={204},
    )
    _s, preview, _b = await _request(
        client,
        headers,
        "POST",
        "/asset-imports/preview",
        {
            "media_type": "sequence",
            "name": f"HTTP Asset {index}",
            "source": {"kind": "host_paths", "paths": [str(path) for path in sources]},
        },
        {200},
    )
    assert preview["allowed"], preview
    await _request(
        client,
        headers,
        "GET",
        f"/asset-imports/preview/{preview['preview_id']}",
        expected={200},
    )
    _s, discard_preview, _b = await _request(
        client,
        headers,
        "POST",
        "/asset-imports/preview",
        {"media_type": "image", "source": {"kind": "host_paths", "paths": [str(sources[0])]}},
        {200},
    )
    await _request(
        client,
        headers,
        "DELETE",
        f"/asset-imports/preview/{discard_preview['preview_id']}",
        expected={204},
    )
    _s, accepted, _b = await _request(
        client,
        headers,
        "POST",
        "/asset-imports",
        {"preview_id": preview["preview_id"], "idempotency_key": f"http-management-{index}"},
        {202},
    )
    receipt = await _poll_import(client, headers, accepted["operation_id"])
    assert receipt["status"] == "completed", receipt
    asset_id = receipt["created"][0]["asset_id"]
    await _request(
        client,
        headers,
        "POST",
        f"/asset-imports/{accepted['operation_id']}/cancel",
        {},
        expected={202},
    )
    await _request(
        client,
        headers,
        "POST",
        f"/asset-imports/{accepted['operation_id']}/retry",
        {"unit_indices": [0], "idempotency_key": f"http-retry-{index}"},
        expected={400, 409, 422},
    )
    await _request(client, headers, "GET", "/storage/operations?limit=50", expected={200})
    await _request(client, headers, "GET", f"/storage/operations/{accepted['operation_id']}", expected={200})
    await _request(
        client,
        headers,
        "POST",
        "/storage/operations/lookup",
        {"kind": "import", "idempotency_key": f"http-management-{index}"},
        expected={200},
    )
    phases["import_ms"] = (time.perf_counter() - media_started) * 1000

    # Asset reads/updates, project references and frame editing.
    asset_started = time.perf_counter()
    _s, detail, _b = await _request(client, headers, "GET", f"/assets/{asset_id}", expected={200})
    _s, files, _b = await _request(
        client,
        headers,
        "GET",
        f"/assets/{asset_id}/files?expected_version={detail['row_version']}&limit=50",
        expected={200},
    )
    assert files["total"] == 2
    file_id = files["items"][0]["file_id"]
    await _request(client, headers, "GET", "/assets/statistics", expected={200})
    await _request(client, headers, "GET", f"/assets/{asset_id}/references?relation=project", expected={200})
    await _request(client, headers, "GET", f"/assets/{asset_id}/provenance", expected={200})
    _s, detail, _b = await _request(
        client,
        headers,
        "PATCH",
        f"/assets/{asset_id}",
        {"expected_version": detail["row_version"], "notes": "http benchmark"},
        {200},
    )
    _s, frame, _b = await _request(
        client,
        headers,
        "PATCH",
        f"/assets/{asset_id}/files/{file_id}",
        {"expected_version": detail["row_version"], "excluded": True},
        {200},
    )
    _s, detail, _b = await _request(client, headers, "GET", f"/assets/{asset_id}", expected={200})
    _s, added, _b = await _request(
        client,
        headers,
        "POST",
        f"/projects/{project['id']}/folders/{folder['folder_id']}/assets",
        {"expected_version": folder["row_version"], "asset_ids": [asset_id]},
        {200, 201},
    )
    await _request(client, headers, "GET", f"/assets/{asset_id}/references?relation=project", expected={200})
    _s, removed, _b = await _request(
        client,
        headers,
        "DELETE",
        f"/projects/{project['id']}/folders/{folder['folder_id']}/assets/{asset_id}",
        {"expected_version": added["row_version"]},
        {200},
    )
    _s, folder_deleted, _b = await _request(
        client,
        headers,
        "DELETE",
        f"/projects/{project['id']}/folders/{folder['folder_id']}",
        {"expected_version": removed["row_version"], "confirmed": True},
        {200},
    )
    await _request(
        client,
        headers,
        "DELETE",
        f"/projects/{project['id']}",
        {"expected_version": folder_deleted["row_version"], "confirmed": True},
        {200, 204},
    )
    phases["asset_ms"] = (time.perf_counter() - asset_started) * 1000

    # Export routes, frame delete and asset delete cleanup.
    cleanup_started = time.perf_counter()
    export_dir.mkdir(parents=True, exist_ok=True)
    _s, destination, _b = await _request(
        client,
        headers,
        "POST",
        "/asset-export-destinations",
        {"directory": str(export_dir)},
        {200, 201},
    )
    _s, export_op, _b = await _request(
        client,
        headers,
        "POST",
        f"/assets/{asset_id}/exports",
        {
            "expected_version": detail["row_version"],
            "destination": destination["destination"],
            "idempotency_key": f"http-export-{index}",
        },
        {202},
    )
    deadline = time.monotonic() + 30
    while True:
        _s, export_receipt, _b = await _request(client, headers, "GET", f"/asset-exports/{export_op['operation_id']}", expected={200})
        if export_receipt["status"] not in ("queued", "running"):
            break
        if time.monotonic() > deadline:
            raise TimeoutError("HTTP export did not finish")
        await asyncio.sleep(0.003)
    assert export_receipt["status"] == "completed", export_receipt
    _s, verify_destination, _b = await _request(
        client,
        headers,
        "POST",
        "/asset-export-destinations",
        {"directory": str(export_dir)},
        {200, 201},
    )
    await _request(
        client,
        headers,
        "POST",
        f"/asset-exports/{export_op['operation_id']}/verify",
        {"destination": verify_destination["destination"]},
        expected={202},
    )
    await _request(
        client,
        headers,
        "POST",
        f"/asset-exports/{export_op['operation_id']}/cancel",
        {},
        expected={202},
    )
    _s, frame_impact, _b = await _request(
        client,
        headers,
        "GET",
        f"/assets/{asset_id}/files/{file_id}/deletion-impact",
        expected={200},
    )
    assert frame_impact["allowed"], frame_impact
    _s, frame_delete, _b = await _request(
        client,
        headers,
        "DELETE",
        f"/assets/{asset_id}/files/{file_id}",
        {
            "expected_version": frame_impact["row_version"],
            "confirmation": frame_impact["confirmation"],
            "idempotency_key": f"http-delete-frame-{index}",
        },
        {200},
    )
    frame_deleted = await _poll_operation(client, headers, frame_delete["operation_id"])
    assert frame_deleted["status"] == "completed", frame_deleted
    _s, remaining, _b = await _request(client, headers, "GET", f"/assets/{asset_id}", expected={200})
    _s, remaining_files, _b = await _request(
        client,
        headers,
        "GET",
        f"/assets/{asset_id}/files?expected_version={remaining['row_version']}&limit=50",
        expected={200},
    )
    missing = remaining_files["items"][0]
    relative = managed_files.asset_relative_key("sequence", remaining["name"], missing["stored_filename"])
    managed_files.managed_path(relative).unlink()
    _s, repair_preview, _b = await _request(
        client,
        headers,
        "POST",
        f"/assets/{asset_id}/files/{missing['file_id']}/repairs",
        {
            "expected_version": remaining["row_version"],
            "source": {"kind": "host_paths", "paths": [str(replacement)]},
            "idempotency_key": f"http-repair-{index}",
        },
        expected={200},
    )
    assert repair_preview["confirmation"], repair_preview
    _s, asset_impact, _b = await _request(client, headers, "GET", f"/assets/{asset_id}/deletion-impact", expected={200})
    assert asset_impact["allowed"], asset_impact
    _s, deleted, _b = await _request(
        client,
        headers,
        "DELETE",
        f"/assets/{asset_id}",
        {
            "expected_version": asset_impact["row_version"],
            "confirmation": asset_impact["confirmation"],
            "idempotency_key": f"http-delete-asset-{index}",
        },
        {200},
    )
    deleted_detail = await _poll_operation(client, headers, deleted["operation_id"])
    assert deleted_detail["status"] == "completed", deleted_detail
    phases["cleanup_ms"] = (time.perf_counter() - cleanup_started) * 1000
    return phases


def run(context: ScenarioContext) -> None:
    artifact_root = (Path(__file__).resolve().parents[2] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    for index in range(context.warmup + context.runs):
        with tempfile.TemporaryDirectory(prefix="http-management-", dir=artifact_root) as temporary:
            root = Path(temporary)
            sources = _sources(root / "sources")
            replacement = root / "replacement.fits"
            fits.writeto(replacement, np.full((64, 64), 900, dtype=np.uint16), overwrite=True)
            bridge = AsyncBridge()
            manager = application(root / "data")
            app = bridge.run(manager.__aenter__())
            client_manager = http_client(app)
            client, headers = bridge.run(client_manager.__aenter__())
            headers = {**headers, "Sec-Fetch-Site": "same-origin"}
            try:
                with app.storage.acquire() as binding:
                    database = binding.services.media.database
                    managed_files = binding.services.media.files
                trial = context.trial(
                    "http-management",
                    index,
                    warmup=index < context.warmup,
                    load={"sequence_files": len(sources), "routes": "catalog+organization+media"},
                    database=database,
                )
                phases: dict[str, float] = {}
                try:

                    def operation():
                        with _scope(trial):
                            return bridge.run(
                                _exercise(
                                    client,
                                    headers,
                                    sources,
                                    replacement,
                                    managed_files,
                                    root / "export",
                                    index,
                                    phases,
                                )
                            )

                    trial.measure(
                        operation,
                        validate=_validate_phases,
                        check="HTTP catalog, organization, import, export, frame deletion and cleanup routes complete",
                        metrics=phases,
                    )
                finally:
                    pass
            finally:
                bridge.run(client_manager.__aexit__(None, None, None))
                bridge.run(manager.__aexit__(None, None, None))
                bridge.close()


SCENARIOS = (
    Scenario(
        id="http.management",
        layer="http",
        business="management_routes",
        title="HTTP equipment, setup, project and media management routes",
        description="Authenticated end-to-end route coverage with real HTTP persistence, import, export, frame deletion and cleanup.",
        owner="benchmark/http",
        entry="benchmark/http/management.py",
        runner=run,
        scales={"smoke": {}, "standard": {}},
        tags=("http", "routes", "equipment", "organization", "media"),
    ),
)
