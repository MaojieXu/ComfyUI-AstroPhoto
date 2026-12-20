"""Measure equipment list queries at the SQLite and Repository boundary."""

from __future__ import annotations

import argparse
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

from sqlalchemy import event

from astrophoto_new.database import Database
from astrophoto_new.database.schema import create_database
from astrophoto_new.schemas.equipment import EquipmentListInput
from astrophoto_new.services.equipment.devices import EquipmentService
from astrophoto_new.services.equipment.tokens import EquipmentTokens
from benchmark.support.common import environment, memory_sampler, prepare_output, summarize, write_report
from benchmark.support.equipment import build_scenarios, seed_equipment, validate_page


class SqlCounter:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self, *_args) -> None:
        self.count += 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 10, 100, 1000])
    parser.add_argument("--limits", nargs="+", type=int, default=None)
    parser.add_argument("--full", action="store_true", help="Use limits 1, 50 and 200")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.limits is None:
        args.limits = [1, 50, 200] if args.full else [50]
    if args.runs < 1 or any(size < 1 for size in args.sizes) or any(not 1 <= limit <= 200 for limit in args.limits):
        parser.error("Use positive sizes, runs and limits in 1..200")
    return args


def run_size(root: Path, size: int, limits: list[int], runs: int) -> tuple[list[dict], dict[str, object]]:
    root.mkdir(parents=True)
    database_path = root / "database.sqlite3"
    create_database(database_path, "bench")
    database = Database(database_path, instance_id="bench")
    counter = SqlCounter()
    event.listen(database._reader, "before_cursor_execute", counter)
    rows: list[dict] = []
    memory: dict[str, object] = {}
    try:
        seed_equipment(database, size)
        service = EquipmentService(database, EquipmentTokens("bench", "bench"))
        scenarios_by_limit = {limit: build_scenarios(service, limit) for limit in limits}
        with memory_sampler() as sampled:
            for limit, scenarios in scenarios_by_limit.items():
                for scenario in scenarios:
                    query = EquipmentListInput.model_validate(scenario.params)
                    for trial in range(runs + 1):
                        counter.count = 0
                        wall_start = time.perf_counter()
                        cpu_start = time.process_time()
                        page = service.list(query)
                        wall_ms = (time.perf_counter() - wall_start) * 1000
                        cpu_ms = (time.process_time() - cpu_start) * 1000
                        validate_page(page, scenario)
                        rows.append(
                            {
                                "size": size,
                                "limit": limit,
                                "scenario": scenario.name,
                                "trial": trial,
                                "warmup": trial == 0,
                                "wall_ms": wall_ms,
                                "cpu_ms": cpu_ms,
                                "sql_count": counter.count,
                                "items": len(page.items),
                                "total": page.total,
                            }
                        )
        memory = {
            "rss_start_mib": sampled["rss_start"] / 2**20,
            "rss_peak_mib": sampled["rss_peak"] / 2**20,
        }
        return rows, memory
    finally:
        event.remove(database._reader, "before_cursor_execute", counter)
        database.close()


def main() -> int:
    args = parse_args()
    output = prepare_output(args.output)
    report = {
        "config": vars(args).copy(),
        "environment": environment("SQLAlchemy", "psutil"),
        "memory": {},
        "rows": [],
        "summary": [],
    }
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        temporary_root = Path(temporary)
        for size in args.sizes:
            rows, memory = run_size(temporary_root / str(size), size, args.limits, args.runs)
            report["rows"].extend(rows)
            report["memory"][str(size)] = memory
            for limit in args.limits:
                for scenario in sorted({row["scenario"] for row in rows if row["limit"] == limit}):
                    samples = [row for row in rows if row["limit"] == limit and row["scenario"] == scenario and not row["warmup"]]
                    summary = summarize(samples, "wall_ms")
                    report["summary"].append({"size": size, "limit": limit, "scenario": scenario, **summary})
                    print(
                        f"size={size:5d} limit={limit:3d} {scenario:14s} "
                        f"median={summary.get('median', 0):8.3f}ms p95={summary.get('p95', 0):8.3f}ms "
                        f"sql={samples[0]['sql_count'] if samples else '-'}",
                        flush=True,
                    )
    write_report(output, report)
    print(f"report: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
