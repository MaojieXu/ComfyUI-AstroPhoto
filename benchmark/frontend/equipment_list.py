"""Run the frontend equipment-list benchmark through the existing Vitest install."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 10, 100, 1000])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.runs < 1 or args.warmup < 0 or any(size < 1 for size in args.sizes):
        parser.error("Use positive sizes and runs")
    return args


def main() -> int:
    args = parse_args()
    output = args.output.expanduser().resolve()
    if output.exists():
        raise SystemExit(f"Choose a fresh benchmark output path: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise SystemExit("pnpm is required to run the frontend benchmark")
    env = dict(os.environ)
    env["ASTROPHOTO_BENCH_OUTPUT"] = str(output)
    env["ASTROPHOTO_BENCH_SIZES"] = json.dumps(args.sizes)
    env["ASTROPHOTO_BENCH_RUNS"] = str(args.runs)
    env["ASTROPHOTO_BENCH_WARMUP"] = str(args.warmup)
    env["ASTROPHOTO_BENCH_FILE"] = "equipment_list.bench.ts"
    subprocess.run(
        [
            pnpm,
            "-C",
            str(ROOT / "src/frontend_new"),
            "exec",
            "vitest",
            "run",
            "--config",
            str(ROOT / "benchmark/frontend/vitest.bench.config.mts"),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    if not output.is_file():
        raise SystemExit(f"Frontend benchmark did not write {output}")
    print(f"report: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
