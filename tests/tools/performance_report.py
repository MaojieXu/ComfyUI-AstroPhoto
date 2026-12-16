"""Profile the project's Python tests one file at a time in separate pytest processes."""

from __future__ import annotations

import argparse
import csv
import json
import os
import stat
import subprocess
import sys
import time
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_INTERVAL = 0.1
MIB = 1024 * 1024


def test_files(only: str | None) -> list[Path]:
    """Follow the same test roots as the default pytest invocation."""
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    roots = config["tool"]["pytest"]["ini_options"]["testpaths"]
    files = {p for root in roots for pattern in ("test_*.py", "*_test.py")
             for p in (ROOT / root).rglob(pattern) if p.is_file()}
    return sorted(p for p in files if not only or only in p.relative_to(ROOT).as_posix())


def temporary_bytes(root: Path) -> int:
    """Sum logical file lengths without following test-created links or junctions."""
    pending = [str(root)]
    total = 0
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue  # A test removed the file between enumeration and stat.
                    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(entry.path)
                    elif stat.S_ISREG(info.st_mode):
                        total += info.st_size
        except (FileNotFoundError, NotADirectoryError):
            continue  # Temporary directory disappeared while sampling.
    return total


@dataclass
class Samples:
    """Track instantaneous peaks and cumulative counters including observed children."""

    peak_rss: int = 0
    peak_temp: int = 0
    cpu: dict[tuple[int, float], float] = field(default_factory=dict)
    writes: dict[tuple[int, float], int] = field(default_factory=dict)
    issues: set[str] = field(default_factory=set)

    def observe(self, root: psutil.Process, temp: Path) -> None:
        """Sample live processes together so their independent RSS peaks are not summed."""
        rss = 0
        processes = [root]
        try:
            processes.extend(root.children(recursive=True))
        except psutil.NoSuchProcess:
            pass
        except psutil.AccessDenied as exc:
            self.issues.add(str(exc))
        for proc in processes:
            try:
                with proc.oneshot():
                    key = (proc.pid, proc.create_time())
                    rss += proc.memory_info().rss
                    times = proc.cpu_times()
                    self.cpu[key] = times.user + times.system
                    if hasattr(proc, "io_counters"):
                        self.writes[key] = proc.io_counters().write_bytes
            except psutil.NoSuchProcess:
                continue
            except psutil.AccessDenied as exc:
                self.issues.add(str(exc))
        self.peak_rss = max(self.peak_rss, rss)
        self.observe_disk(temp)

    def observe_disk(self, temp: Path) -> None:
        """Mark incomplete readings when Windows denies access to a temporary file."""
        try:
            self.peak_temp = max(self.peak_temp, temporary_bytes(temp))
        except OSError as exc:
            self.issues.add(str(exc))


def stop_worker(root: psutil.Process, worker: subprocess.Popen) -> None:
    """Stop only the pytest process launched here and its remaining children."""
    try:
        children = root.children(recursive=True)
    except psutil.NoSuchProcess:
        children = []
    for proc in reversed(children):
        try:
            proc.kill()
        except psutil.NoSuchProcess:
            continue
    if worker.poll() is None:
        worker.kill()
    worker.wait()
    psutil.wait_procs(children, timeout=5)


def measure(path: Path, temp: Path, log: Path, xml: Path, timeout: float, samples: Samples) -> tuple[str, int, float]:
    """Capture pytest output to a file so a full pipe cannot stall a large suite."""
    command = [sys.executable, "-m", "pytest", path.relative_to(ROOT).as_posix(), "-q",
               "--no-header", "-p", "no:cacheprovider", "--basetemp", str(temp / "pytest"),
               "--junitxml", str(xml)]
    env = dict(os.environ, TMPDIR=str(temp), TMP=str(temp), TEMP=str(temp), PYTHONIOENCODING="utf-8")
    started = time.perf_counter()
    with log.open("wb") as output:
        worker = subprocess.Popen(command, cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
        root = psutil.Process(worker.pid)
        try:
            while worker.poll() is None:
                samples.observe(root, temp)
                remaining = timeout - (time.perf_counter() - started)
                if remaining <= 0 and worker.poll() is None:
                    stop_worker(root, worker)
                    return "timeout", worker.returncode, time.perf_counter() - started
                try:
                    worker.wait(timeout=max(0, min(SAMPLE_INTERVAL, remaining)))
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if worker.poll() is None:
                stop_worker(root, worker)
    return ("ok" if worker.returncode == 0 else "failed"), worker.returncode, time.perf_counter() - started


def read_cases(xml: Path) -> list[dict]:
    """Read durations including fixture setup and teardown from pytest JUnit XML."""
    cases = []
    for test in ET.parse(xml).iter("testcase"):
        status = next((s for s in ("error", "failure", "skipped") if test.find(s) is not None), "passed")
        cases.append({"name": test.attrib["name"], "classname": test.get("classname", ""),
                      "seconds": float(test.attrib["time"]), "status": status})
    return cases


def run_file(path: Path, timeout: float, logs: Path, index: int) -> dict:
    """Run one file and retain its log and metrics even on failure or timeout."""
    log = logs / f"{index:04d}-{path.stem}.log"
    xml = log.with_suffix(".xml")
    samples = Samples()
    # Keep pytest paths outside the checkout. Some architecture tests distinguish
    # repository files from temporary examples by their path relative to ROOT.
    with TemporaryDirectory(prefix="ap-perf-") as directory:
        temp = Path(directory)
        status, code, elapsed = measure(path, temp, log, xml, timeout, samples)
        samples.observe_disk(temp)
    try:
        cases = read_cases(xml)
    except (OSError, ET.ParseError) as exc:
        samples.issues.add(f"Cannot read pytest results at {xml}: {exc}")
        cases = []
        if status == "ok":
            status = "missing-results"
    return {
        "file": path.relative_to(ROOT).as_posix(),
        "status": status,
        "exit_code": code,
        "tests": len(cases),
        "wall_seconds": round(elapsed, 3),
        "case_seconds": round(sum(case["seconds"] for case in cases), 3),
        "cpu_seconds": round(sum(samples.cpu.values()), 3),
        "peak_memory_mb": round(samples.peak_rss / MIB, 3),
        "peak_temp_mb": round(samples.peak_temp / MIB, 3),
        "write_mb": round(sum(samples.writes.values()) / MIB, 3) if samples.writes else None,
        "summary": next((line for line in reversed(log.read_text(encoding="utf-8", errors="replace").splitlines())
                         if line.strip()), ""),
        "log": str(log),
        "issues": sorted(samples.issues),
        "cases": cases,
    }


def save_report(report: Path, rows: list[dict]) -> None:
    """Replace the JSON checkpoint atomically and export spreadsheet-friendly rankings."""
    partial = report.with_suffix(".json.tmp")
    partial.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    partial.replace(report)
    with report.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as stream:
        columns = [key for key in rows[0] if key != "cases"]
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row["wall_seconds"], reverse=True))
    with report.with_suffix(".cases.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["file", "classname", "name", "seconds", "status"])
        writer.writeheader()
        cases = ({"file": row["file"], **case} for row in rows for case in row["cases"])
        writer.writerows(sorted(cases, key=lambda case: case["seconds"], reverse=True))


def describe(rows: list[dict], top: int) -> None:
    """Report high-cost files for each metric and the slowest parameterized cases."""
    print(f"\n{len(rows)} files, {sum(r['tests'] for r in rows)} test cases, "
          f"{sum(r['wall_seconds'] for r in rows):.1f}s total file time")
    for metric in ("wall_seconds", "case_seconds", "cpu_seconds", "peak_memory_mb", "peak_temp_mb", "write_mb"):
        measured = [row for row in rows if row[metric] is not None]
        print(f"\n{metric} (MB columns use MiB):")
        for row in sorted(measured, key=lambda r: r[metric], reverse=True)[:top]:
            print(f"  {row[metric]:10.3f}  {row['file']}  {row['status']}")
    print("\nSlowest cases (seconds):")
    cases = ((case["seconds"], r["file"], case["name"]) for r in rows for case in r["cases"])
    for seconds, filename, name in sorted(cases, reverse=True)[:top]:
        print(f"  {seconds:10.3f}  {filename}::{name}")


def main() -> int:
    """Profile all configured test roots or narrow the run to a path substring."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="only run files whose relative path contains this text")
    parser.add_argument("--top", type=int, default=20, help="rows per ranking (default 20)")
    parser.add_argument("--timeout", type=float, default=600, help="per-file timeout in seconds (default 600)")
    parser.add_argument("--json", type=Path, help="new report path (default .artifact/test-performance/report-<time>.json)")
    args = parser.parse_args()
    if args.top < 1 or not 0 < args.timeout < float("inf"):
        parser.error("--top and --timeout must be positive and finite")
    files = test_files(args.only)
    if not files:
        parser.error("No test files matched")
    report = args.json or ROOT / ".artifact" / "test-performance" / f"report-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    if report.suffix != ".json":
        parser.error("--json must end with .json")
    logs = report.with_suffix(".logs")
    if any(report.with_suffix(suffix).exists() for suffix in (".json", ".csv", ".cases.csv", ".logs")):
        parser.error(f"Report already exists. Choose a new filename: {report}")
    logs.mkdir(parents=True)
    rows = []
    print(f"Python {sys.version.split()[0]} | {len(files)} test files | Reports: {report}", flush=True)
    for index, path in enumerate(files, start=1):
        print(f"[{index}/{len(files)}] {path.relative_to(ROOT).as_posix()}", flush=True)
        row = run_file(path, args.timeout, logs, index)
        rows.append(row)
        save_report(report, rows)
        print(f"  {row['status']}  {row['wall_seconds']:.2f}s  RSS {row['peak_memory_mb']:.1f} MiB  "
              f"temp {row['peak_temp_mb']:.1f} MiB  writes {row['write_mb']} MiB", flush=True)
        for issue in row["issues"]:
            print(f"  Measurement incomplete: {issue}", file=sys.stderr)
    describe(rows, args.top)
    return 0 if all(row["status"] == "ok" for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
