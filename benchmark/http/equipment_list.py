"""Measure the real HTTP equipment list route against a direct Service baseline."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from benchmark.support.common import environment, memory_sampler, prepare_output, summarize, write_report
from benchmark.support.equipment import build_scenarios, seed_equipment, validate_page
from benchmark.support.runtime import application, http_client

from astrophoto_new.api.router import BASE
from astrophoto_new.schemas.equipment import EquipmentListInput


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 10, 100, 1000])
    parser.add_argument("--limits", nargs="+", type=int, default=[50])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.runs < 1 or any(size < 1 for size in args.sizes) or any(not 1 <= limit <= 200 for limit in args.limits):
        parser.error("Use positive sizes, runs and limits in 1..200")
    return args


async def run_size(root: Path, size: int, limits: list[int], runs: int) -> tuple[list[dict], dict[str, object]]:
    rows: list[dict] = []
    memory: dict[str, object] = {}
    async with application(root) as app:
        with app.storage.acquire() as binding:
            service = binding.services.equipment
            seed_equipment(service.database, size)
            scenarios_by_limit = {limit: build_scenarios(service, limit) for limit in limits}
        async with http_client(app, groups=("equipment",)) as (client, headers):
            with memory_sampler() as sampled:
                for limit, scenarios in scenarios_by_limit.items():
                    for scenario in scenarios:
                        params = scenario.params
                        query = EquipmentListInput.model_validate(params)
                        url = BASE + "/equipment?" + urlencode(params)

                        async def http_once() -> dict:
                            start = time.perf_counter()
                            cpu = time.process_time()
                            async with client.get(url, headers=headers) as response:
                                raw = await response.read()
                            wall_ms = (time.perf_counter() - start) * 1000
                            cpu_ms = (time.process_time() - cpu) * 1000
                            if response.status != 200:
                                raise AssertionError((response.status, raw[:300]))
                            parse_start = time.perf_counter()
                            body = json.loads(raw)
                            parse_ms = (time.perf_counter() - parse_start) * 1000
                            body.pop("request_id", None)
                            validate_page(body, scenario)
                            return {
                                "wall_ms": wall_ms,
                                "cpu_ms": cpu_ms,
                                "parse_ms": parse_ms,
                                "bytes": len(raw),
                            }

                        def direct_once() -> dict:
                            start = time.perf_counter()
                            cpu = time.process_time()
                            page = service.list(query)
                            wall_ms = (time.perf_counter() - start) * 1000
                            cpu_ms = (time.process_time() - cpu) * 1000
                            validate_page(page, scenario)
                            return {"wall_ms": wall_ms, "cpu_ms": cpu_ms}

                        for trial in range(runs + 1):
                            order = ("direct", "http") if trial % 2 == 0 else ("http", "direct")
                            for path in order:
                                result = await http_once() if path == "http" else direct_once()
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
        "environment": environment("aiohttp", "SQLAlchemy", "psutil"),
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
                scenarios = sorted({row["scenario"] for row in rows if row["limit"] == limit})
                for scenario in scenarios:
                    for path in ("direct", "http"):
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
