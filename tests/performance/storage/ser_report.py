"""Build a per-stage Markdown report. Only exclusive times enter the breakdown."""

import argparse
import json
from pathlib import Path
from statistics import median

MIB = 2**20
STAGES = {
    "Preflight": ["preview", "_resolve_sources"],
    "Source access": ["source"],
    "Decoder / SER read": ["decode", "ser_read"],
    "Frame conversion": ["frame_format"],
    "SER write": ["write", "ser_writer", "convert"],
    "Staging / sync": ["write_stage"],
    "File identity": ["file_identity"],
    "Path checks": ["checked_path", "directory_identity", "regular_file"],
    "Publish moves": ["add_staged_file", "verify_asset_stage", "publish_asset_stage"],
    "DB transactions": ["db_write", "db_read", "_set_item", "verify_identity", "_commit"],
    "Coordination / receipt": ["submit", "execute", "_update_state", "_update_item", "receipt", "get"],
}


def stage(row, keys):
    return sum(row["exclusive"].get(key, 0) for key in keys)


def summary(data):
    """Summarize the recorded SER import samples."""
    print("# SER import benchmark")
    print(data["os"], data["cpu"], "Python", data["python"], "PyAV", data["av"], "NumPy", data["numpy"])
    for name in dict.fromkeys(row["case"] for row in data["rows"]):
        rows = [r for r in data["rows"] if r["case"] == name and not r["plain"]]
        if len(rows) != data["runs"]:
            print(name, "incomplete")
            continue
        for r in rows:
            assert abs(sum(stage(r, keys) for keys in STAGES.values()) - r["total"]) < 0.003
        suffix, w, h, n = data["cases"][name]
        plain = next(r for r in data["rows"] if r["case"] == name and r["plain"])
        print(f"\n## {name}: {suffix} {w}x{h} x {n}")
        print("No stage hooks: {:.3f}s. Timed runs:".format(plain["total"]), [round(r["total"], 3) for r in rows])
        r = rows[0]
        print("Input {:.2f} MiB, output {:.2f} MiB".format(r["input_bytes"] / MIB, r["output_bytes"] / MIB))

        def med(fn, *, rows=rows):
            """Compute the median for one recorded SER measurement."""
            return median(fn(row) for row in rows)

        print(
            "Median {:.3f}s, {:.1f} fps, {:.1f} output MiB/s, CPU {:.3f}s, RSS baseline {:.1f} MiB, peak {:.1f} MiB, increase {:.1f} MiB".format(
                med(lambda x: x["total"]),
                med(lambda x: x["fps"]),
                med(lambda x: x["output_bytes"] / x["total"] / MIB),
                med(lambda x: x["cpu"]),
                med(lambda x: x["rss_start"] / MIB),
                med(lambda x: x["peak"] / MIB),
                med(lambda x: (x["peak"] - x["rss_start"]) / MIB),
            )
        )
        print(
            "Transactions (read/write):",
            r["calls"]["db_read"],
            r["calls"]["db_write"],
            "file identity checks:",
            r["calls"].get("file_identity", 0),
        )
        print("\n|Stage|ms|Share %|RSS peak MiB|\n|---|---:|---:|---:|")
        for label, keys in STAGES.items():
            times = med(lambda x, *, keys=keys: stage(x, keys))
            peaks = [max((r["rss"].get(key, 0) for key in keys), default=0) for r in rows]
            peak = f"{median(peaks) / MIB:.1f}" if all(peaks) else "-"
            print(f"|{label}|{1000 * times:.1f}|{100 * med(lambda x, *, keys=keys: stage(x, keys) / x['total']):.1f}|{peak}|")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    summary(json.loads(parser.parse_args().report.read_text(encoding="utf8")))
