"""Measure MCP discovery and call_tool for the equipment list operation."""

from __future__ import annotations

import argparse
import asyncio
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastmcp import Client

from benchmark.support.common import environment, memory_sampler, prepare_output, summarize, write_report
from benchmark.support.equipment import build_scenarios, seed_equipment, validate_page
from benchmark.support.runtime import application

from astrophoto_new.schemas.equipment import EquipmentListInput


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 10, 100, 1000])
    parser.add_argument("--limits", nargs="+", type=int, default=[50])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.runs < 1 or any(size < 1 for size in args.sizes) or any(not 1 <= limit <= 200 for limit in args.limits):
        parser.error("Use positive sizes, runs and limits in 1..200")
    return args


async def call_equipment(client: Client, params: dict[str, object]) -> dict:
    result = await client.call_tool("call_tool", {"name": "equipment_list", "arguments": params})
    if result.is_error:
        raise RuntimeError("MCP equipment_list failed")
    page = result.structured_content
    if not isinstance(page, dict):
        raise AssertionError(type(page))
    return page


async def run_size(root: Path, size: int, limits: list[int], runs: int) -> tuple[list[dict], dict[str, object]]:
    rows: list[dict] = []
    memory: dict[str, object] = {}
    async with application(root, listener=True) as app:
        with app.storage.acquire() as binding:
            service = binding.services.equipment
            seed_equipment(service.database, size)
            scenarios_by_limit = {limit: build_scenarios(service, limit) for limit in limits}
        assert app.listener is not None and app.listener.details().url is not None
        async with Client(app.listener.details().url) as client:
            with memory_sampler() as sampled:
                for limit, scenarios in scenarios_by_limit.items():
                    for scenario in scenarios:
                        params = scenario.params
                        query = EquipmentListInput.model_validate(params)

                        async def mcp_discovery() -> dict:
                            start = time.perf_counter()
                            cpu = time.process_time()
                            result = await client.call_tool("list_category_tools", {"category": "equipment"})
                            if result.is_error:
                                raise RuntimeError("MCP discovery failed")
                            return {
                                "wall_ms": (time.perf_counter() - start) * 1000,
                                "cpu_ms": (time.process_time() - cpu) * 1000,
                            }

                        async def mcp_once() -> dict:
                            start = time.perf_counter()
                            cpu = time.process_time()
                            page = await call_equipment(client, params)
                            wall_ms = (time.perf_counter() - start) * 1000
                            cpu_ms = (time.process_time() - cpu) * 1000
                            validate_page(page, scenario)
                            return {"wall_ms": wall_ms, "cpu_ms": cpu_ms}

                        def direct_once() -> dict:
                            start = time.perf_counter()
                            cpu = time.process_time()
                            page = service.list(query)
                            wall_ms = (time.perf_counter() - start) * 1000
                            cpu_ms = (time.process_time() - cpu) * 1000
                            validate_page(page, scenario)
                            return {"wall_ms": wall_ms, "cpu_ms": cpu_ms}

                        for trial in range(runs + 1):
                            order = ("direct", "mcp") if trial % 2 == 0 else ("mcp", "direct")
                            discovery = await mcp_discovery()
                            rows.append(
                                {
                                    "size": size,
                                    "limit": limit,
                                    "scenario": "discovery",
                                    "path": "mcp",
                                    "trial": trial,
                                    "warmup": trial == 0,
                                    **discovery,
                                }
                            )
                            for path in order:
                                result = await mcp_once() if path == "mcp" else direct_once()
                                rows.append(
                                    {
                                        "size": size,
                                        "limit": limit,
                                        "scenario": scenario.name,
                                        "path": path,
                                        "trial": trial,
                                        "warmup": trial == 0,
                                        **result,
                                    }
                                )
            memory = {
                "rss_start_mib": sampled["rss_start"] / 2**20,
                "rss_peak_mib": sampled["rss_peak"] / 2**20,
            }
    return rows, memory


async def async_main(args: argparse.Namespace) -> int:
    output = prepare_output(args.output)
    report = {
        "config": vars(args).copy(),
        "environment": environment("fastmcp", "mcp", "psutil"),
        "memory": {},
        "rows": [],
        "summary": [],
    }
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        root = Path(temporary)
        for size in args.sizes:
            rows, memory = await run_size(root / str(size), size, args.limits, args.runs)
            report["rows"].extend(rows)
            report["memory"][str(size)] = memory
            for limit in args.limits:
                for scenario in sorted({row["scenario"] for row in rows if row["limit"] == limit}):
                    paths = ("mcp",) if scenario == "discovery" else ("direct", "mcp")
                    for path in paths:
                        samples = [
                            row
                            for row in rows
                            if row["limit"] == limit and row["scenario"] == scenario and row["path"] == path and not row["warmup"]
                        ]
                        summary = summarize(samples, "wall_ms")
                        report["summary"].append({"size": size, "limit": limit, "scenario": scenario, "path": path, **summary})
                        print(
                            f"size={size:5d} {scenario:14s} {path:6s} "
                            f"median={summary.get('median', 0):8.3f}ms p95={summary.get('p95', 0):8.3f}ms",
                            flush=True,
                        )
    write_report(output, report)
    print(f"report: {output}")
    return 0


def main() -> int:
    return asyncio.run(async_main(parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
