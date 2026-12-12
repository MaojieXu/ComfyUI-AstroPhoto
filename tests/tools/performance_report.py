"""Measure wall time, CPU time, and peak memory for each pytest test file."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_INTERVAL = 0.1
SUMMARY = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)")


def test_files(only: str | None) -> list[Path]:
    files = sorted([*(ROOT / "tests").rglob("test_*.py"),
                    *(ROOT / "src/astrophoto_software").rglob("test_*.py")])
    if only:
        files = [path for path in files if only in path.as_posix()]
    return files


def tree_usage(process: psutil.Process, peak_cpu: dict[int, float]) -> int:
    """Return current RSS of the process tree and update per-PID CPU peaks."""
    total = 0
    for item in [process, *process.children(recursive=True)]:
        try:
            total += item.memory_info().rss
            times = item.cpu_times()
            peak_cpu[item.pid] = max(peak_cpu.get(item.pid, 0.0), times.user + times.system)
        except psutil.Error:
            continue
    return total


def run_file(path: Path, timeout: float) -> dict:
    """Run one test file in its own pytest process and sample its resource use."""
    started = time.perf_counter()
    process = subprocess.Popen(
        [sys.executable, "-m", "pytest", str(path), "-q", "--no-header", "-p", "no:cacheprovider"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    root = psutil.Process(process.pid)
    peak_memory = 0
    peak_cpu: dict[int, float] = {}
    timed_out = False
    while process.poll() is None:
        try:
            peak_memory = max(peak_memory, tree_usage(root, peak_cpu))
        except psutil.Error:
            pass
        if time.perf_counter() - started > timeout:
            timed_out = True
            process.kill()
            break
        time.sleep(SAMPLE_INTERVAL)
    output, _ = process.communicate()
    wall = time.perf_counter() - started
    tail = next((line for line in reversed(output.splitlines()) if line.strip()), "")
    status = "timeout" if timed_out else ("ok" if process.returncode == 0 else "failed")
    return {
        "file": path.relative_to(ROOT).as_posix(),
        "status": status,
        "exit_code": process.returncode,
        "tests": sum(int(count) for count, _ in SUMMARY.findall(tail)),
        "wall_seconds": round(wall, 2),
        "cpu_seconds": round(sum(peak_cpu.values()), 2),
        "peak_memory_mb": round(peak_memory / (1024 * 1024), 1),
        "summary": tail,
    }


def describe(rows: list[dict], top: int) -> None:
    """Print ranked tables for wall time, CPU time, and peak memory."""
    rows = sorted(rows, key=lambda item: item["wall_seconds"], reverse=True)
    print(f"{'file':<64} {'tests':>5} {'wall':>8} {'cpu':>8} {'peak MB':>9}  status")
    for row in rows[:top]:
        print(f"{row['file']:<64} {row['tests']:>5} {row['wall_seconds']:>8.2f} {row['cpu_seconds']:>8.2f} "
              f"{row['peak_memory_mb']:>9.1f}  {row['status']}")
    total_wall = sum(row["wall_seconds"] for row in rows)
    total_cpu = sum(row["cpu_seconds"] for row in rows)
    print(f"\n{len(rows)} files: wall {total_wall:.1f}s, cpu {total_cpu:.1f}s")
    print(f"Slowest {min(top, len(rows))}:")
    for row in rows[:top]:
        print(f"  {row['wall_seconds']:>8.2f}s  {row['file']}")
    print(f"Highest peak memory {min(top, len(rows))}:")
    for row in sorted(rows, key=lambda item: item["peak_memory_mb"], reverse=True)[:top]:
        print(f"  {row['peak_memory_mb']:>8.1f} MB  {row['file']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure per-file pytest wall time, CPU time, and peak memory.")
    parser.add_argument("--only", help="only run files whose relative path contains this text")
    parser.add_argument("--top", type=int, default=20, help="rows to show in ranked tables (default 20)")
    parser.add_argument("--timeout", type=float, default=600, help="per-file timeout in seconds (default 600)")
    parser.add_argument("--json", help="report path (default .artifact/test-performance/report-<time>.json)")
    args = parser.parse_args()

    files = test_files(args.only)
    if not files:
        print("No test files matched.")
        return 1
    print(f"Measuring {len(files)} test files; each runs in its own pytest process.")
    rows = []
    for index, path in enumerate(files, start=1):
        print(f"[{index}/{len(files)}] {path.relative_to(ROOT).as_posix()}", flush=True)
        rows.append(run_file(path, args.timeout))

    report = Path(args.json) if args.json else (
        ROOT / ".artifact" / "test-performance" / f"report-{datetime.now():%Y%m%d-%H%M%S}.json")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print()
    describe(rows, args.top)
    print(f"\nJSON report: {report}")
    return 0 if all(row["status"] == "ok" for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
