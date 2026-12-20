"""Summarize saved import_batch reports; overlapping worker time is not wall time."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import median


def summarize(path):
    groups = defaultdict(list)
    for r in json.loads(path.read_text(encoding="utf8")):
        workers = r["workers"]
        groups[(r["kind"], workers, r["count"], r["width"], r["height"])].append(r)
    for (kind, workers, n, w, h), rows in sorted(groups.items()):
        wall = median(r["total"] for r in rows)
        rss = median(r["rss_peak"] - r["rss_start"] for r in rows) / 2**20
        print(f"{path.stem} {kind} {workers}w {n}x{w}x{h} {len(rows)} runs {wall:.4f}s {n / wall:.2f} files/s delta RSS {rss:.1f} MiB")
        if "calls" not in rows[0]:
            continue
        print("phase: calls inclusive_ms exclusive_ms written_MiB")
        for key in rows[0]["calls"]:
            calls, inc, exc, volume = (median(r[field].get(key, 0) for r in rows) for field in ("calls", "seconds", "exclusive", "bytes"))
            print(f"{key}: {calls} {inc * 1000:.2f} {exc * 1000:.2f} {volume / 2**20:.2f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", type=Path, nargs="+")
    for report in parser.parse_args().paths:
        summarize(report)
