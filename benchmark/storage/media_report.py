"""Print reproducible import rankings from the saved per-trial JSON."""

import argparse
import json
from pathlib import Path
from statistics import median


def report(path: Path):
    data = json.loads(path.read_text(encoding="utf8"))
    n = data["config"]["runs"]
    print(f"\n{path.name} ({n} measured runs; medians, lower elapsed time wins)")
    print("| Input | Method | Import ms | Convert ms | CPU ms | Input MiB/s | RSS peak MiB |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for case in data["config"]["cases"]:
        by_method = {}
        for row in data["rows"]:
            if row["case"] == case:
                by_method.setdefault(row["method"], []).append(row)
        timings = []
        for name, rows in by_method.items():
            if any("error" in r for r in rows) or sorted(r["trial"] for r in rows) != list(range(n + 1)):
                print(f"| {case} | {name} | excluded | | | | |")
                continue
            measured = [r for r in rows if r["trial"]]
            elapsed = median(r["total_s"] for r in measured)
            convert = "-" if measured[0]["convert_s"] is None else f"{1000 * median(r['convert_s'] for r in measured):.1f}"
            cpu = 1000 * median(r["cpu_s"] for r in measured)
            rate = measured[0]["input_bytes"] / elapsed / 2**20
            rss = f"{median(r['rss_peak'] for r in measured) / 2**20:.1f}" if "rss_peak" in measured[0] else "-"
            timings.append((elapsed, f"| {case} | {name} | {1000 * elapsed:.1f} | {convert} | {cpu:.1f} | {rate:.1f} | {rss} |"))
        for _, line in sorted(timings):
            print(line)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("reports", nargs="+", type=Path)
    for filename in parser.parse_args().reports:
        report(filename)
