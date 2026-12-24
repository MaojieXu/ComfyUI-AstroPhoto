"""Verify recorded runs before aggregating; never impute missing spans."""

import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from astropy.io import fits

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from tests.support.postgres import open_postgres_connection as inspect_library

root = Path(__file__).resolve().parents[5]

base = root / ".artifact/performance"
out = base / "image-results"
out.mkdir(exist_ok=True)
source = Path(sys.argv[1])
original = fits.getdata(source, ext=0)
assert original.shape == (5008, 6652)
rows = []
resources = []
samples = defaultdict(list)


def read(name):
    """Load recorded image measurements for reporting."""
    return [json.loads(line) for line in (work / (name + ".jsonl")).read_text().splitlines()]


def record(group, name, ms):
    assert ms >= -1, (group, name, ms)
    rows.append([work.name, group, name, round(ms, 4)])
    samples[group, name].append(ms)


for case in sys.argv[2:]:
    work = base / ("image-" + case)
    home = work / "custom_nodes" / root.name / ".artifact/image-demo/.astrophoto"
    with inspect_library(home) as connection:
        assert connection.execute("select count(*) from assets").fetchone() == (1,)
        row = connection.execute(
            "select managed_file_format,managed_file_size_bytes,managed_file_position,managed_file_sample_type from managed_files"
        ).fetchall()
        assert row == [("npy", 133252992, 0, "float32")], row
    files = list(home.rglob("*.npy"))
    assert len(files) == 1 and not list(home.rglob("*.fit*"))
    arr = np.load(files[0], mmap_mode="r", allow_pickle=False)
    assert arr.shape == (1, 5008, 6652, 1) and arr.dtype == np.float32 and arr.flags.c_contiguous
    np.testing.assert_array_equal(original, arr[0, :, :, 0])
    assert json.loads((work / "closed.json").read_text())[1] == 0
    events = read("events")
    for event in events:
        if event[1:4] == ["end", "image.py", "execute_image"] and event[4]:
            node, dtype, shape, values = event[4]
            assert dtype == "torch.float32" and shape == list(arr.shape)
            if node == "1":
                np.testing.assert_array_equal(values, original[[0, 0, -1, -1, 2504], [0, -1, 0, -1, 3326]])
    steps = read("steps")
    times = {name: t for t, name in steps}
    starts = defaultdict(list)
    spans = defaultdict(list)
    traces = []
    for ev in events:
        t = ev[0] / 1e6
        if ev[1] == "start":
            starts[ev[3]].append(t)
        elif ev[1] == "end":
            name = ev[3]
            if starts[name]:
                start = starts[name].pop()
                spans[name].append((start, t))
                record("functions", name, t - start)
            if name == "ImageBridge.run":
                traces.append(ev[4])
    assert len(traces) == 6 and len(set(t["pid"] for t in traces)) == 1
    assert [t["seq"] for t in traces] == list(range(1, 7))
    assert len(spans["load_matrix"]) == 3, spans["load_matrix"]

    def duration(name, i=0, *, spans=spans):
        """Read one interval from the current sample's stage spans."""
        a, b = spans[name][i]
        return b - a

    record("import", "P01 upload", duration("import_routes.<locals>.upload"))
    record("import", "P02 preview", duration("preview"))
    record("import", "P03 commit", duration("commit"))
    record("import", "P04 read_pixels", duration("read_pixels"))
    record("import", "P05 write_stage excluding read", duration("write_stage") - duration("read_pixels"))
    record("import", "P06 publish excluding prepare", duration("_publish_image_batch") - duration("prepare_file"))
    record("import", "P07 published to count", times["count"] - spans["_publish_image_batch"][0][1])
    record("import", "P08 thumbnail", duration("AssetPreviewService._read"))
    record("import", "P09 launch to ready", (read("resources")[0][0] - events[0][0]) / 1e6)
    record("import", "P10 drag to linked", times["linked"] - times["drag"])
    record("import", "selection to details", times["details"] - times["selection"])
    record("import", "confirm to listed", times["listed"] - times["confirm"])
    record("formal", "queue to verified", times["formal done"] - times["formal"])
    ((draws, ui),) = read("display")
    assert len(draws) == 10
    prompts = [t for t, k, v in ui if k == "send" and v == "/api/prompt"]
    renders = [t for t, k, v in ui if k == "send" and str(v).endswith("/nodes/render")]
    pixels = [t for t, k, v in ui if k == "pixels" and v == 33313216]
    headers = [t for t, k, v in ui if k == "headers" and v[0].endswith("/nodes/render") and v[1:] == [200, "uint8"]]
    assert len(headers) == len(renders) == len(pixels) == 10 and len(prompts) == 5
    triggers = [t for t, k in steps if k == "trigger" or k.startswith(("target ", "display "))]
    for i, (start, draw) in enumerate(zip(triggers, draws, strict=True)):
        group = "cold" if i == 0 else "retune" if i < 5 else "display_warmup" if i == 5 else "display"

        def add(name, ms, *, group=group):
            """Record a timing under the current sample group."""
            record(group, name, ms)

        assert draw[1:3] == [6652, 5008]
        add("total", draw[3] - start)
        add("P25 render request to bytes", pixels[i] - renders[i])
        add("P25 headers", headers[i] - renders[i])
        add("P25 body", pixels[i] - headers[i])
        add("P26 bytes to second frame", draw[3] - pixels[i])
        add("P26 bytes to draw", draw[0] - pixels[i])
        add("P24 render_panel", duration("render_panel", i))
        if i >= 5:
            add("P29 interact to request", renders[i] - start)
            continue
        first = spans["execute_image"][0 if not i else i + 1][0]
        add("P11 before POST", prompts[i] - start)
        add("P12 POST to execution", first - prompts[i])
        if i == 0:
            add("P13 load_matrix", duration("load_matrix", 1))
            add("P14 source excluding load", duration("execute_image") - duration("load_matrix", 1))
        trace = traces[i]
        a = trace["stages"]
        if i == 0:
            add("P15 CLI ready", (trace["ready"] - trace["start"]) / 1e6)
            add("P16 worker ready", (trace["connected"] - trace["ready"]) / 1e6)
        add("P17 submit", (a[0] - trace["prepare"]) / 1e6)
        add("P18 XISF load", (a[1] - a[0]) / 1e6)
        add("P19 autostretch", (a[2] - a[1]) / 1e6)
        add("P20 TIFF output", (trace["end"] - a[2]) / 1e6)
        add("P21 post bridge to queue done", spans["PromptQueue.task_done"][i][1] - spans["ImageBridge.run"][i][1])
        add("P22 queue done to render", renders[i] - spans["PromptQueue.task_done"][i][1])
        add("P17 XISF prepare and check", (trace["send"] - trace["mapped"]) / 1e6)
        add("P20 TIFF save", (a[3] - a[2]) / 1e6)
        add("P20 host mapping", (trace["map_end"] - trace["map_start"]) / 1e6)
        add("bridge", (trace["end"] - trace["start"]) / 1e6)
    for a, b in spans["statistics"]:
        record("display+MCP", "P23 statistics", b - a)
    for i, (start, end, name, args, body, lengths) in enumerate(read("client")):
        if not body["ok"]:
            assert body["error"] == "PREVIEW_STALE"
            continue
        if name == "list_canvas":
            record("MCP", "P27 list_canvas", (end - start) / 1e6)
            continue
        assert lengths and body["images"][0]["original_size"] == [6652, 5008]
        if name == "crop_preview":
            assert body["images"][0]["region"] == [3070, 2248, 512, 512]
        if name == "get_preview":
            assert body["images"][0]["image_size"] == [1024, 771]
        record("MCP", "P28 " + name + " " + str(args.get("stretch", "default")), (end - start) / 1e6)
        if i >= 7:
            record("MCP", "P28 repeated full", (end - start) / 1e6)
            for fn in ("_observe", "encode_png", "observe"):
                matching = [b - a for a, b in spans[fn] if start / 1e6 - 1 <= a <= b <= end / 1e6 + 1]
                assert len(matching) == 1
                record("MCP", "P28 repeated " + fn, matching[0])
    record("shutdown", "P30 close", duration("ImageBridge._close", -1))
    groups = defaultdict(list)
    for row in read("resources")[1:]:
        groups[tuple(row[1:4])].append(row)
    for key, vals in groups.items():
        resources.append(
            [
                case,
                *key,
                max(v[5] for v in vals),
                vals[-1][5],
                round(vals[-1][4] - vals[0][4], 3),
                *[vals[-1][i] - vals[0][i] for i in range(7, 11)],
            ]
        )
    sql = [e for e in events if e[1] == "sql"]
    print(case, len(sql), "SQL", sum(e[3] for e in sql) / 1e6, "ms", sum(e[1:3] == ["gc", "stop"] for e in events), "collections")


def write(name, fields, data):
    with (out / name).open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(fields.split())
        writer.writerows(data)


write("samples.csv", "case group metric ms", rows)
write("resources.csv", "case group pid executable max_private last_private cpu_s reads writes read_bytes write_bytes", resources)
summary = []
for key, vals in sorted(samples.items()):
    n = len(vals)
    summary.append(
        [
            *key,
            n,
            round(statistics.median(vals), 3),
            round(min(vals), 3),
            round(max(vals), 3),
            round(100 * (max(vals) - min(vals)) / statistics.median(vals), 2) if statistics.median(vals) > 0 else "",
            round(sorted(vals)[math.ceil(n * 0.95) - 1], 3) if n >= 20 else "",
        ]
    )
write("summary.csv", "group metric n median_ms min_ms max_ms spread_pct p95_ms", summary)
(out / "manifest.json").write_text(
    json.dumps(dict(source=str(source), cases=sys.argv[2:], shape=arr.shape, bytes=arr.nbytes), ensure_ascii=False), encoding="utf8"
)
