"""Measure a cross-entry media journey on an isolated real ComfyUI host."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx
import numpy as np
import psutil
from astropy.io import fits
from fastmcp import Client

from benchmark.support.common import environment, prepare_output, summarize, write_report
from tests_new.support.host.environment import (
    ADDRESS,
    E2E,
    HTTP_PORT,
    MCP_URL,
    check_port,
    child_command,
    prepare,
)

BASE = "/api/astrophoto/v1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("Use positive runs")
    return args


def _write_frames(root: Path, label: str, count: int = 3) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True)
    paths = []
    for index in range(count):
        path = root / f"{label}_{index:02d}.fits"
        fits.writeto(
            path,
            np.full((128, 128), 1000 + index, dtype=np.uint16),
            overwrite=True,
        )
        paths.append(path)
    return paths


async def _expect(response: httpx.Response, expected: set[int]) -> dict:
    if response.status_code not in expected:
        raise AssertionError((response.request.method, response.request.url, response.status_code, response.text[:500]))
    if response.status_code == 204 or not response.content:
        return {}
    return response.json()


async def _mcp_call(client: Client, name: str, arguments: dict):
    result = await client.call_tool("call_tool", {"name": name, "arguments": arguments})
    if result.is_error:
        raise RuntimeError(f"MCP call failed: {name}")
    return result.structured_content


async def _wait_import(http: httpx.AsyncClient, operation_id: int, limit: int) -> dict:
    deadline = time.monotonic() + 60
    while True:
        receipt = await _expect(await http.get(BASE + f"/asset-imports/{operation_id}?limit={limit}"), {200})
        if receipt["status"] not in ("queued", "running"):
            return receipt
        if time.monotonic() > deadline:
            raise TimeoutError("host import did not finish")
        await asyncio.sleep(0.005)


async def _wait_export(http: httpx.AsyncClient, operation_id: int) -> dict:
    deadline = time.monotonic() + 60
    while True:
        receipt = await _expect(await http.get(BASE + f"/asset-exports/{operation_id}"), {200})
        if receipt["status"] not in ("queued", "running"):
            return receipt
        if time.monotonic() > deadline:
            raise TimeoutError("host export did not finish")
        await asyncio.sleep(0.005)


async def _wait_operation(http: httpx.AsyncClient, operation_id: int) -> dict:
    deadline = time.monotonic() + 60
    while True:
        detail = await _expect(await http.get(BASE + f"/storage/operations/{operation_id}"), {200})
        if detail["status"] not in ("queued", "running"):
            return detail
        if time.monotonic() > deadline:
            raise TimeoutError("host operation did not finish")
        await asyncio.sleep(0.005)


async def measure(
    app_evidence: dict,
    process: subprocess.Popen,
    run: Path,
    runs: int,
    startup_ms: float,
) -> list[dict]:
    headers = {
        "X-AstroPhoto-Local": "1",
        "X-AstroPhoto-Runtime-ID": app_evidence["runtime"],
        "X-AstroPhoto-Instance-ID": app_evidence["instance"],
        "Sec-Fetch-Site": "same-origin",
    }
    rows: list[dict] = []
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{HTTP_PORT}", headers=headers, timeout=30) as http, Client(MCP_URL) as mcp:
        ready_started = time.perf_counter()
        await _expect(await http.get(BASE + "/status"), {200})
        await _expect(await http.get(BASE + "/mcp"), {200})
        await _expect(await http.request("POST", BASE + "/mcp/retry", json={}), {200})
        ready_ms = (time.perf_counter() - ready_started) * 1000
        for trial in range(runs + 1):
            warmup = trial == 0
            suffix = uuid4().hex[:8]
            name = f"Journey {trial} {suffix}"
            frames = _write_frames(run / "sources", f"journey_{trial}_{suffix}", 3)
            setup_started = time.perf_counter()
            project = await _expect(
                await http.post(BASE + "/projects", json={"name": name + " project"}),
                {200, 201},
            )
            preview_started = time.perf_counter()
            plan = await _expect(
                await http.post(
                    BASE + "/asset-imports/preview",
                    json={
                        "media_type": "sequence",
                        "name": name,
                        "source": {"kind": "host_paths", "paths": [str(path) for path in frames]},
                    },
                ),
                {200},
            )
            preview_ms = (time.perf_counter() - preview_started) * 1000
            assert plan["allowed"], plan
            commit_started = time.perf_counter()
            accepted = await _expect(
                await http.post(
                    BASE + "/asset-imports",
                    json={"preview_id": plan["preview_id"], "idempotency_key": f"import-{suffix}"},
                ),
                {202},
            )
            commit_ms = (time.perf_counter() - commit_started) * 1000
            receipt = await _wait_import(http, accepted["operation_id"], 10)
            import_done = time.perf_counter()
            assert receipt["status"] == "completed" and receipt["created_count"] == 1, receipt
            asset_id = receipt["created"][0]["asset_id"]

            readback_started = time.perf_counter()
            search = await _mcp_call(mcp, "asset_search", {"q": name, "limit": 10})
            assert any(item["id"] == asset_id for item in search["items"]), search
            detail = await _mcp_call(mcp, "asset_get", {"asset_id": asset_id})
            assert detail["id"] == asset_id and detail["file_count"] == len(frames)
            readback_ms = (time.perf_counter() - readback_started) * 1000

            project_started = time.perf_counter()
            added = await _expect(
                await http.post(
                    BASE + f"/projects/{project['id']}/folders/{project['root_folder_id']}/assets",
                    json={"expected_version": project["row_version"], "asset_ids": [asset_id]},
                ),
                {200, 201},
            )
            references = await _mcp_call(mcp, "asset_references", {"asset_id": asset_id, "relation": "project"})
            assert references["total"] >= 1, references
            project_ms = (time.perf_counter() - project_started) * 1000

            preview_image_started = time.perf_counter()
            image_response = await http.get(BASE + f"/assets/{asset_id}/preview?expected_version={detail['row_version']}")
            assert image_response.status_code == 200 and image_response.headers["content-type"].startswith("image/jpeg")
            assert image_response.content.startswith(b"\xff\xd8")
            preview_image_ms = (time.perf_counter() - preview_image_started) * 1000

            export_dir = run / f"export-{suffix}"
            export_dir.mkdir()
            export_started = time.perf_counter()
            destination = await _expect(
                await http.post(BASE + "/asset-export-destinations", json={"directory": str(export_dir)}),
                {200, 201},
            )
            export_accepted = await _expect(
                await http.post(
                    BASE + f"/assets/{asset_id}/exports",
                    json={
                        "expected_version": detail["row_version"],
                        "destination": destination["destination"],
                        "idempotency_key": f"export-{suffix}",
                    },
                ),
                {202},
            )
            export_receipt = await _wait_export(http, export_accepted["operation_id"])
            assert export_receipt["status"] == "completed", export_receipt
            exported_files = list((export_dir / export_receipt["output_name"]).glob("*.fits"))
            assert len(exported_files) == len(frames)
            export_ms = (time.perf_counter() - export_started) * 1000

            cleanup_started = time.perf_counter()
            removed = await _expect(
                await http.request(
                    "DELETE",
                    BASE + f"/projects/{project['id']}/folders/{project['root_folder_id']}/assets/{asset_id}",
                    json={"expected_version": added["row_version"]},
                ),
                {200},
            )
            await _expect(
                await http.request(
                    "DELETE",
                    BASE + f"/projects/{project['id']}",
                    json={"expected_version": removed["row_version"], "confirmed": True},
                ),
                {200, 204},
            )
            impact = await _expect(await http.get(BASE + f"/assets/{asset_id}/deletion-impact"), {200})
            assert impact["allowed"], impact
            deleted_receipt = await _expect(
                await http.request(
                    "DELETE",
                    BASE + f"/assets/{asset_id}",
                    json={
                        "expected_version": impact["row_version"],
                        "confirmation": impact["confirmation"],
                        "idempotency_key": f"delete-{suffix}",
                    },
                ),
                {200},
            )
            deleted = await _wait_operation(http, deleted_receipt["operation_id"])
            assert deleted["status"] == "completed" and not deleted["cleanup_pending"], deleted
            assert deleted["result"] and deleted["result"].get("deleted") is True, deleted
            cleanup_ms = (time.perf_counter() - cleanup_started) * 1000
            host = psutil.Process(process.pid)
            total_ms = (import_done - setup_started) * 1000 + readback_ms + project_ms + preview_image_ms + export_ms + cleanup_ms
            rows.append(
                {
                    "trial": trial,
                    "warmup": warmup,
                    "startup_ms": startup_ms,
                    "ready_ms": ready_ms,
                    "project_setup_ms": (preview_started - setup_started) * 1000,
                    "import_preview_ms": preview_ms,
                    "import_commit_ms": commit_ms,
                    "import_wait_ms": (import_done - commit_started) * 1000,
                    "mcp_readback_ms": readback_ms,
                    "project_reference_ms": project_ms,
                    "preview_image_ms": preview_image_ms,
                    "export_ms": export_ms,
                    "cleanup_ms": cleanup_ms,
                    "total_ms": total_ms,
                    "host_rss_mib": host.memory_info().rss / 2**20,
                    "frames": len(frames),
                }
            )
            for path in frames:
                path.unlink(missing_ok=True)
    return rows


def main() -> int:
    args = parse_args()
    output = prepare_output(args.output)
    check_port(ADDRESS)
    check_port(("127.0.0.1", 8766))
    run = E2E / f"benchmark-media-{uuid4().hex[:10]}"
    run.mkdir(parents=True)
    base, env = prepare(run, "equipment")
    log_path = run / "host.log"
    process = None
    startup_started = time.perf_counter()
    try:
        with log_path.open("wb") as log:
            process = subprocess.Popen(
                child_command("equipment"),
                cwd=base,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        ready = run / "equipment-ready.json"
        deadline = time.monotonic() + 120
        while not ready.is_file():
            if process.poll() is not None:
                raise RuntimeError(f"Isolated host exited early; see {log_path}")
            if time.monotonic() > deadline:
                raise TimeoutError(f"Isolated host did not become ready; see {log_path}")
            time.sleep(0.25)
        evidence = json.loads(ready.read_text(encoding="utf8"))
        startup_ms = (time.perf_counter() - startup_started) * 1000
        rows = asyncio.run(measure(evidence, process, run, args.runs, startup_ms))
        metrics = (
            "startup_ms",
            "ready_ms",
            "project_setup_ms",
            "import_preview_ms",
            "import_commit_ms",
            "import_wait_ms",
            "mcp_readback_ms",
            "project_reference_ms",
            "preview_image_ms",
            "export_ms",
            "cleanup_ms",
            "total_ms",
        )
        report = {
            "environment": environment("fastmcp", "httpx", "psutil"),
            "rows": rows,
            "summary": [{"metric": metric, **summarize([row for row in rows if not row["warmup"]], metric)} for metric in metrics],
        }
        write_report(output, report)
        print(f"report: {output}")
        return 0
    finally:
        (run / "equipment-stop").write_text("stop", encoding="utf8")
        if process is not None:
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=10)
        if not args.keep and run.exists() and run.resolve().is_relative_to(E2E.resolve()):
            shutil.rmtree(run)


if __name__ == "__main__":
    raise SystemExit(main())
