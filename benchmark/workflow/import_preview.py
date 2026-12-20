"""Measure the sequence import preview workflow without HTTP, MCP or the host."""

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

import numpy as np
from astropy.io import fits

from astrophoto_new.core.config.media import MediaSettings
from astrophoto_new.database import Database
from astrophoto_new.database.schema import create_database
from astrophoto_new.schemas.media import HostPathsSource, MediaImportInput
from astrophoto_new.services.assets import AssetService, AssetTokens
from astrophoto_new.services.media import MediaRuntime
from astrophoto_new.services.media.imports.preview import preview, revoke_plan
from astrophoto_new.storage.layout import StorageLayout
from astrophoto_new.storage.media import ManagedMediaFiles
from benchmark.support.common import environment, memory_sampler, prepare_output, summarize, write_report
from benchmark.support.runtime import InlineRunner


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 10, 100])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.runs < 1 or any(size < 1 for size in args.sizes):
        parser.error("Use positive sizes and runs")
    return args


def run_size(root: Path, size: int, runs: int) -> tuple[list[dict], dict[str, object]]:
    root.mkdir(parents=True)
    database_path = root / "database.sqlite3"
    create_database(database_path, "bench")
    database = Database(database_path, instance_id="bench")
    storage_root = root / ".astrophoto"
    storage_root.mkdir()
    files = ManagedMediaFiles(StorageLayout(storage_root))
    settings = MediaSettings()
    runner = InlineRunner(database, settings)
    runtime = MediaRuntime(
        database=database,
        assets=AssetService(database, AssetTokens("bench", "bench"), files),
        files=files,
        runner=runner,
        settings=settings,
        runtime_id="bench",
    )
    source_root = root / "sources"
    source_root.mkdir()
    paths = []
    for index in range(size):
        path = source_root / f"frame_{index:05d}.fits"
        fits.writeto(path, np.full((16, 16), index, dtype=np.uint16), overwrite=True)
        paths.append(path)
    request = MediaImportInput(
        media_type="sequence",
        source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths]),
    )
    rows: list[dict] = []
    try:
        with memory_sampler() as sampled:
            for trial in range(runs + 1):
                wall_start = time.perf_counter()
                cpu_start = time.process_time()
                plan = preview(runtime, request)
                wall_ms = (time.perf_counter() - wall_start) * 1000
                cpu_ms = (time.process_time() - cpu_start) * 1000
                if not plan.allowed or plan.input_file_count != size or plan.planned_asset_count != 1:
                    raise AssertionError((plan.allowed, plan.input_file_count, plan.planned_asset_count, plan.blockers))
                revoke_plan(runtime, plan.preview_id, caller_scope="workbench")
                rows.append(
                    {
                        "size": size,
                        "trial": trial,
                        "warmup": trial == 0,
                        "wall_ms": wall_ms,
                        "cpu_ms": cpu_ms,
                        "per_file_ms": wall_ms / size,
                        "input_bytes": sum(path.stat().st_size for path in paths),
                        "items": len(plan.items),
                    }
                )
        memory = {
            "rss_start_mib": sampled["rss_start"] / 2**20,
            "rss_peak_mib": sampled["rss_peak"] / 2**20,
        }
        return rows, memory
    finally:
        database.close()


def main() -> int:
    args = parse_args()
    output = prepare_output(args.output)
    report = {
        "config": vars(args).copy(),
        "environment": environment("astropy", "fitsio", "psutil"),
        "memory": {},
        "rows": [],
        "summary": [],
    }
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        root = Path(temporary)
        for size in args.sizes:
            rows, memory = run_size(root / str(size), size, args.runs)
            report["rows"].extend(rows)
            report["memory"][str(size)] = memory
            samples = [row for row in rows if not row["warmup"]]
            summary = summarize(samples, "wall_ms")
            report["summary"].append({"size": size, **summary})
            print(
                f"frames={size:5d} median={summary.get('median', 0):9.3f}ms "
                f"p95={summary.get('p95', 0):9.3f}ms per_file={summary.get('median', 0) / size:8.3f}ms",
                flush=True,
            )
    write_report(output, report)
    print(f"report: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
