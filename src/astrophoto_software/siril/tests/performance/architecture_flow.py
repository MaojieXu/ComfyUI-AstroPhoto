"""Single warm RGB comparison per architecture, with offline reporting."""

import argparse
import json
import threading
import time

import numpy as np
import psutil
from astropy.io import fits
from perf_resources import Sampler, intervals
from tests.support.postgres import open_postgres_connection as inspect_library
from tune_flow import contract, launch, preflight, read, root, save, shape, source, workspace

base = root / ".artifact/performance/rgb-arch"
variants = (*"ABCDEF", "E5", "E3", "E4", "EX", "E2", "Ecombo", "EX-live", "EX-ref")


class Peers(Sampler):
    def __init__(self, host, driver, work):
        super().__init__(host, driver)
        self.path = work / "peers.json"
        self.extra = threading.Thread(target=self.observe)
        self.extra.start()

    def observe(self):
        while not self.stop.wait(0.01):
            try:
                pids = read(self.path)
                break
            except (FileNotFoundError, json.JSONDecodeError):
                continue
        else:
            return
        processes = [psutil.Process(pid) for pid in pids]
        while not self.stop.is_set():
            for role, p in zip(("siril", "worker"), processes, strict=True):
                try:
                    with p.oneshot():
                        cpu = p.cpu_times()
                        io = p.io_counters()
                        self.rows.append(
                            dict(
                                pid=p.pid,
                                role=role,
                                ns=time.time_ns(),
                                rss=p.memory_info().rss,
                                cpu_ms=(cpu.user + cpu.system) * 1000,
                                read=io.read_bytes,
                                write=io.write_bytes,
                            )
                        )
                except psutil.Error:
                    return
            self.stop.wait(self.interval)

    def finish(self, path):
        self.stop.set()
        self.extra.join()
        super().finish(path)


def run(key):
    if key != "EX-ref":
        raise ValueError("Use --offline for archived variants")
    preflight([])
    folder = base / key
    folder.mkdir(parents=True)
    save(folder / "plan.json", dict(expanded=["render", "render.server", "render.server.panel"], architecture=key))
    save(folder / "contract.json", contract())
    if key != "A" and read(base / "A/contract.json") != contract():
        raise ValueError("Input changed")
    launch(folder, source, "tune", lambda host, driver: Peers(host, driver, workspace(folder)))


def diff(a, b):
    if a.shape != b.shape or a.dtype != b.dtype:
        raise ValueError((a.shape, b.shape, a.dtype, b.dtype))
    count = 0
    maximum = 0.0
    for i in range(0, a.shape[1], 64):
        x, y = a[:, i : i + 64], b[:, i : i + 64]
        if not np.isfinite(x).all():
            raise ValueError("Nonfinite pixels")
        count += int(np.count_nonzero(x != y))
        maximum = max(maximum, float(np.max(np.abs(x.astype(np.float64) - y))))
    return [count, maximum]


def report(key):
    """Combine architecture measurements with the stored image evidence."""
    folder = base / key
    work = workspace(folder)
    b = read(work / "browser.json")
    t = b["timing"]
    first, f = t["frames"]
    start, end = t["edit"], f["end"]
    calls = [c for c in t["calls"] if start <= c["start"] <= end]
    (prompt,) = [c for c in calls if c["path"].endswith("/prompt")]
    (r,) = [c for c in calls if c["path"].endswith("nodes/render")]
    _, ((cold, v1), (hot, v2)) = read(work / "bridge.json")
    pids = read(work / "peers.json")
    if any([x["pid"], x["worker"][0]] != pids for x in (cold, hot)) or (cold["seq"], hot["seq"], v1, v2, t["previous"]) != (
        1,
        2,
        0.25,
        0.29,
        0.25,
    ):
        raise ValueError("Unexpected session")
    if (
        b["errors"]
        or first["end"] > start
        or r["status"] != 200
        or prompt["status"] != 200
        or r["format"] != "uint8"
        or r["bytes"] != np.prod(shape)
        or [f["height"], f["width"]] != shape[1:3]
        or not (work / "last.png").exists()
    ):
        raise ValueError("Missing display evidence")
    samples = [json.loads(line) for line in (folder / "resources.jsonl").read_text().splitlines()]
    rows = intervals(samples, round(start * 1e6), round(end * 1e6))
    if not {"host", "siril", "worker", "renderer"} <= {x["role"] for x in rows}:
        raise ValueError("Missing process samples")
    data = work / "custom_nodes" / root.name / ".artifact/image-demo/.astrophoto"
    with inspect_library(data) as db:
        if db.execute("select count(*) from assets").fetchone() != (1,) or db.execute(
            "select media_operation_status from asset_operations where media_operation_kind='import'"
        ).fetchall() != [("completed",)]:
            raise ValueError("Invalid isolated library")

    (matrix,) = data.rglob("*.npy")
    raw = np.load(matrix, mmap_mode="r")
    with fits.open(source, memmap=True) as hdus:
        for i in range(0, shape[1], 64):
            np.testing.assert_array_equal(raw[0, i : i + 64], hdus[0].data[:, i : i + 64].transpose(1, 2, 0))
    ref = workspace(base / "A")
    out = np.load(work / "output.npy", mmap_mode="r")
    if list(out.shape) != shape or out.dtype != np.float32 or np.array_equal(raw, out) or contract() != read(folder / "contract.json"):
        raise ValueError("Invalid output or changed input")
    pixels = np.memmap(work / "pixels.bin", mode="r", dtype="u1").reshape(shape)
    if key == "A":
        for i in range(0, shape[1], 64):
            np.testing.assert_array_equal(pixels[:, i : i + 64], np.rint(np.clip(out[:, i : i + 64].astype("f8"), 0, 1) * 255))
    result = dict(
        variant=key,
        wall=end - start,
        edit=prompt["start"] - start,
        compute=r["start"] - prompt["start"],
        render=r["end"] - r["start"],
        paint=end - r["end"],
        first=first["end"] - b["steps"]["trigger"],
        bridge=(hot["end"] - hot["start"]) / 1e6,
        cli=pids[0],
        worker=pids[1],
        browser=b["version"],
        requests=len(calls),
        image_diff=diff(out, np.load(ref / "output.npy", mmap_mode="r")),
        display_diff=diff(pixels, np.memmap(ref / "pixels.bin", mode="r", dtype="u1").reshape(shape)),
        io={name: hot.get(name, 0) for name in ("input_bytes", "output_bytes")},
        resources=rows,
    )
    if key in ("EX-live", "EX-ref"):
        if cold["cache_hit"] or not hot["cache_hit"] or len(hot["stages"]) != 4:
            raise ValueError("Unexpected EX cache or worker state")
        if result["image_diff"][0] or result["display_diff"][0]:
            raise ValueError("Output differs from baseline")
        a, b, c, d = hot["stages"]
        result["exchange_ms"] = {
            k: (z - left) / 1e6
            for k, left, z in (
                ("prepare", hot["start"], hot["mapped"]),
                ("cache_check" if key == "EX-live" else "input_reuse", hot["mapped"], hot["send"]),
                ("submit", hot["send"], a),
                ("load", a, b),
                ("autostretch", b, c),
                ("save", c, d),
                ("reply", d, hot["map_start"]),
                ("mapping", hot["map_start"], hot["map_end"]),
                ("finish", hot["map_end"], hot["end"]),
            )
        }
    save(folder / "report.json", result)
    print({k: v for k, v in result.items() if k != "resources"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("key", choices=variants)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if not args.offline:
        run(args.key)
    report(args.key)
