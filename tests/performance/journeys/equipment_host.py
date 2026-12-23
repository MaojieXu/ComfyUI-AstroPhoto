"""Measure an isolated real-host equipment journey across HTTP and MCP."""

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

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx
import psutil
from fastmcp import Client

from tests.support.host.environment import (
    ADDRESS,
    E2E,
    HTTP_PORT,
    MCP_URL,
    check_port,
    child_command,
    prepare,
)
from tests.performance.support.common import environment, prepare_output, summarize, write_report


BASE = "/api/astrophoto/v1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--keep", action="store_true", help="Keep the isolated host directory")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("Use positive runs")
    return args


async def measure(app_evidence: dict, process: subprocess.Popen, runs: int) -> list[dict]:
    headers = {
        "X-AstroPhoto-Local": "1",
        "X-AstroPhoto-Runtime-ID": app_evidence["runtime"],
        "X-AstroPhoto-Instance-ID": app_evidence["instance"],
    }
    rows: list[dict] = []
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{HTTP_PORT}", headers=headers, timeout=20) as http, Client(MCP_URL) as mcp:
        for trial in range(runs + 1):
            name = f"Benchmark {trial} {uuid4().hex[:6]}"
            create_start = time.perf_counter()
            created = await mcp.call_tool(
                "call_tool",
                {
                    "name": "equipment_create",
                    "arguments": {"name": name, "product_name": "ASI 2600", "equipment_type": "camera"},
                },
            )
            if created.is_error or not isinstance(created.structured_content, dict):
                raise RuntimeError("MCP equipment_create failed")
            item = created.structured_content
            create_ms = (time.perf_counter() - create_start) * 1000

            list_start = time.perf_counter()
            listed = await http.get(BASE + "/equipment?limit=200")
            if listed.status_code != 200:
                raise AssertionError((listed.status_code, listed.text))
            listed_body = listed.json()
            list_ms = (time.perf_counter() - list_start) * 1000
            if listed_body["total"] < 1:
                raise AssertionError(listed_body)

            update_start = time.perf_counter()
            updated = await http.patch(
                BASE + f"/equipment/{item['id']}",
                json={"expected_version": 1, "notes": "benchmark"},
            )
            if updated.status_code != 200:
                raise AssertionError((updated.status_code, updated.text))
            update_ms = (time.perf_counter() - update_start) * 1000

            get_start = time.perf_counter()
            fetched = await mcp.call_tool("call_tool", {"name": "equipment_get", "arguments": {"id": item["id"]}})
            if fetched.is_error or not isinstance(fetched.structured_content, dict):
                raise RuntimeError("MCP equipment_get failed")
            get_ms = (time.perf_counter() - get_start) * 1000
            if fetched.structured_content.get("notes") != "benchmark":
                raise AssertionError(fetched.structured_content)

            host = psutil.Process(process.pid)
            rows.append(
                {
                    "trial": trial,
                    "warmup": trial == 0,
                    "create_ms": create_ms,
                    "list_ms": list_ms,
                    "update_ms": update_ms,
                    "get_ms": get_ms,
                    "total_ms": create_ms + list_ms + update_ms + get_ms,
                    "host_rss_mib": host.memory_info().rss / 2**20,
                }
            )

            # Remove the temporary device after timing so later trials keep the same list size.
            impact = await http.get(BASE + f"/equipment/{item['id']}/deletion-impact")
            if impact.status_code != 200:
                raise AssertionError((impact.status_code, impact.text))
            confirmation = impact.json().get("confirmation")
            if not isinstance(confirmation, str):
                raise AssertionError(impact.json())
            deleted = await http.request(
                "DELETE",
                BASE + f"/equipment/{item['id']}",
                json={"expected_version": 2, "confirmation": confirmation},
            )
            if deleted.status_code != 204:
                raise AssertionError((deleted.status_code, deleted.text))
    return rows


def main() -> int:
    args = parse_args()
    output = prepare_output(args.output)
    check_port(ADDRESS)
    check_port(("127.0.0.1", 8766))
    run = E2E / f"benchmark-equipment-{uuid4().hex[:10]}"
    run.mkdir(parents=True)
    base, env = prepare(run, "equipment")
    log_path = run / "host.log"
    process = None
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
        rows = asyncio.run(measure(evidence, process, args.runs))
        report = {
            "config": vars(args).copy(),
            "environment": environment("fastmcp", "httpx", "psutil"),
            "host": evidence,
            "rows": rows,
            "summary": [
                {"metric": metric, **summarize([row for row in rows if not row["warmup"]], metric)}
                for metric in ("create_ms", "list_ms", "update_ms", "get_ms", "total_ms")
            ],
        }
        for summary in report["summary"]:
            print(
                f"{summary['metric']:10s} median={summary.get('median', 0):8.3f}ms p95={summary.get('p95', 0):8.3f}ms",
                flush=True,
            )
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
