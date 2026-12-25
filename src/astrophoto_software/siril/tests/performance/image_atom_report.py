"""Aggregate completed image_suite UI and agent cases without replaying a prompt."""

import csv
import json
import math
import re
import statistics as stats
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from astropy.io import fits

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from tests.support.postgres import open_postgres_connection as inspect_library

ROOT = Path(__file__).resolve().parents[5]

BASE = ROOT / ".artifact/performance"
ORIGINAL = Path(r"C:\Users\Administrator\Desktop\娴嬭瘯鏁版嵁\NGC 7000\NA Nebula DSW - Hdrz57x600.fit")
rows = []
sql = []
source_lines = []
files = []
resources = []
cases = []
timeline_rows = []


def read(work, name):
    return json.loads((work / (name + ".json")).read_text(encoding="utf8"))


def lines(work, name):
    with (work / (name + ".jsonl")).open(encoding="utf8") as f:
        return [json.loads(x) for x in f]


def save(folder, name, header, items):
    with (folder / name).open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(header.split())
        writer.writerows(items)


def collect(label, original):
    """Collect image timings and verify them against the recorded library."""
    work = BASE / ("image-" + label)
    assert work.resolve().parent == BASE and read(work, "closed")[1] == 0
    home = work / "custom_nodes" / ROOT.name / ".artifact/image-demo/.astrophoto"
    with inspect_library(home) as connection:
        assert connection.execute("select count(*) from assets").fetchone() == (1,)
        assert connection.execute(
            "select managed_file_format,managed_file_size_bytes,managed_file_position,managed_file_sample_type from managed_files"
        ).fetchall() == [("npy", 133252992, 0, "float32")]
    registered = list(home.rglob("*.npy"))
    assert len(registered) == 1 and not list(home.rglob("*.fit*"))
    matrix = np.load(registered[0], mmap_mode="r", allow_pickle=False)
    assert matrix.shape == (1, 5008, 6652, 1) and matrix.dtype == np.float32
    np.testing.assert_array_equal(matrix[0, :, :, 0], original)
    browser = read(work, "browser")
    assert not browser["errors"], browser["errors"]
    agent = (work / "agent.json").exists()
    detail = (work / "worker.jsonl").exists()
    mode = "trace" if detail else "control"
    path = "MCP" if agent else "UI"
    s = browser["steps"]
    ui = browser["timing"]
    cases.append([label, path, mode, browser["version"], ORIGINAL.stat().st_size, matrix.nbytes])
    pid_rows = defaultdict(list)
    for rec in lines(work, "resources")[1:]:
        pid_rows[tuple(rec[1:4])].append(rec)
    for key, samples in pid_rows.items():
        first, last = samples[0], samples[-1]
        resources.append([label, *key, max(x[5] for x in samples), last[5], *[last[i] - first[i] for i in (4, 7, 8, 9, 10)]])
    calls = ui["calls"]
    prompts = [r for r in calls if r["path"] == "/api/prompt"]
    render = [r for r in calls if r["path"].endswith("/nodes/render")]
    assert len(prompts) == 5 and all(x["status"] == 200 for x in prompts)
    assert len(render) == len(ui["frames"]) == (0 if agent else 5)
    if not agent:
        assert s["centervalue"] == 115
    aux = lines(work, "aux" if detail else "events")
    hosts = lines(work, "host") if detail else []
    workers = lines(work, "worker") if detail else []
    if detail:
        bridges = [x for x in hosts if x[4] == "ImageBridge.run"]
        assert len(bridges) == 5 and len({x[6]["pid"] for x in bridges}) == 1
        assert [x[6]["seq"] for x in bridges] == [1, 2, 3, 4, 5]
        outputs = [x[6] for x in hosts if x[4] == "execute_image"]
        assert len(outputs) == 6 and all(x[1:3] == [[1, 5008, 6652, 1], "torch.float32"] for x in outputs)
        assert outputs[0][-1] == original[2504, 3326] and len({x[-1] for x in outputs[1:]}) == 5
    gc_starts = [r[0] / 1e6 for r in aux if r[1:] == ["gc", "start", 2]]
    gc_ends = [r[0] / 1e6 for r in aux if r[1:] == ["gc", "stop", 2]]
    stage = "1.import"
    trial = 0

    def timeline(start, end, points):
        assert points and abs(points[-1][1] - end) < 0.001
        prev = start
        for step, (metric, at) in enumerate(points, 1):
            assert at >= prev, (label, stage, trial, metric, at - prev)
            timeline_rows.append(
                [label, mode, stage, trial, step, metric, round(prev - start, 5), round(at - start, 5), round(at - prev, 5)]
            )
            prev = at
        assert abs(sum(x[-1] for x in timeline_rows[-len(points) :]) - (end - start)) < 0.001

    def add(key, ms, count=1, kind="part"):
        rows.append([label, mode, stage, trial, kind, key, count, round(ms, 5)])

    def span(key, a, b, kind="part"):
        add(key, b - a, kind=kind)

    def window(a, b):
        for lo in gc_starts:
            if a <= lo < b:
                hi = next((v for v in gc_ends if v >= lo), None)
                if hi:
                    span("gc2", lo, hi, "overlap")
        if not detail:
            return {}
        buckets = defaultdict(list)
        for rec in hosts + workers:
            if a <= rec[0] / 1e6 < b:
                buckets[rec[4]].append(rec)
        for name, items in buckets.items():
            add(name, sum(x[1] - x[0] for x in items) / 1e6, len(items), "function")
            costs = defaultdict(lambda: [0, 0])
            for _, _, _, file, _, _, _, marks in items:
                for num, n, ns, code in marks:
                    entry = costs[file, num, code]
                    entry[0] += n
                    entry[1] += ns
            for (file, num, code), (n, ns) in costs.items():
                source_lines.append([label, stage, trial, file, name, num, n, round(ns / 1e6, 5), code])
        statements = defaultdict(list)
        for r in aux:
            if r[1] == "sql" and a <= r[0] / 1e6 < b:
                table = re.search(r"\b(?:FROM|UPDATE|INTO)\s+([\w.]+)", r[3], re.I)
                statements[r[3].split()[0], table[1] if table else "other"].append(r[2])
        for key, ns in statements.items():
            sql.append([label, stage, trial, *key, len(ns), round(sum(ns) / 1e6, 5)])
        add("cursor execute", sum(map(sum, statements.values())) / 1e6, sum(map(len, statements.values())), "nested")
        return buckets

    def line(name, match, key, items=None):
        selected = buckets[name] if items is None else items
        hits = [mark for row in selected for mark in row[7] if match in mark[3]]
        if not hits:
            raise KeyError((label, stage, name, match))
        val = sum(mark[2] for mark in hits) / 1e6
        add(key, val, sum(mark[1] for mark in hits), "line")
        return val

    def req(suffix):
        return next(x for x in calls if x["path"].endswith(suffix))

    upload = next(r for r in calls if "/asset-uploads/" in r["path"])
    preview = req("/asset-imports/preview")
    confirm = req("/asset-imports")
    assert upload["status"] == 201 and preview["status"] < 300 and confirm["status"] < 300
    table = [r for r in calls if r["path"].endswith("/assets") and s["confirm"] < r["start"] < s["count"]]
    span("total", s["selection"], s["listed"], "total")
    span("select to details", s["selection"], s["details"], "nested")
    span("confirm to row", s["confirm"], s["listed"], "nested")
    marks = [
        s["selection"],
        s["selected"],
        upload["start"],
        upload["headers"],
        preview["start"],
        preview["headers"],
        s["details"],
        s["confirm"],
        confirm["start"],
        confirm["headers"],
        s["count"],
        s["listed"],
    ]
    titles = [
        "file selection",
        "dispatch check",
        "upload to headers",
        "to preview",
        "preview to headers",
        "preview to details click done",
        "confirm readiness",
        "dispatch confirm",
        "commit to headers",
        "headers to count",
        "count to row",
    ]
    for key, lo, hi in zip(titles, marks[:-1], marks[1:], strict=True):
        span(key, lo, hi)
    if table:
        add("asset list requests incl parallel", sum(r["headers"] - r["start"] for r in table), len(table), "overlap")
    buckets = window(s["selection"] - 15, s["listed"] + 30)
    if detail:
        upload_fn = "import_routes.<locals>.upload"
        assert sum(x[6] for x in buckets["UploadWriter.write"]) == ORIGINAL.stat().st_size
        assert sum(x[6] for x in buckets["_BudgetedWriter.write"]) == registered[0].stat().st_size
        line(upload_fn, "async for chunk", "receive chunks")
        wait = line(upload_fn, "partial(writer.write", "await chunk writes")
        write = line("UploadWriter.write", "_stream.write(upload_chunk_bytes)", "upload stream writes")
        add("write dispatch and checks", wait - write, kind="residual")
        line("UploadWriter.finish", "os.fsync", "upload fsync")
        line("read_pixels", "hdus[0].data", "FITS data")
        line("read_pixels", "raw = _native_pixels(", "FITS native endian")
        line("write_matrix", "hwc =", "axis layout")
        line("write_matrix", "matrix = np.ascontiguousarray", "C layout")
        save_time = line("write_matrix", "_write_npy(", "NPY output")
        data_time = line("_BudgetedWriter.write", "super().write", "NPY stream writes")
        add("NPY serialization and checks", save_time - data_time, kind="residual")
        line("write_stage", "os.fsync", "NPY fsync")
        line("_publish_image_batch", "runtime.database.open_write_transaction()", "operation transaction boundaries")
        for name in ("UploadWriter.write", "_BudgetedWriter.write"):
            items = buckets[name]
            files.append([label, name, len(items), sum(x[6] for x in items), sum(x[1] - x[0] for x in items) / 1e6])

    def overlap(name, a, b):
        duration = 0
        for lo in gc_starts:
            hi = next((v for v in gc_ends if v >= lo), None)
            if hi:
                duration += max(0, min(hi, b) - max(lo, a))
        add(name, duration, kind="overlap")

    clicks = [(t, title.strip()) for t, title in ui["clicks"]]
    check, details, confirm_click, list_click = [
        next(t for t, title in clicks if title == name) for name in ("Check files", "Enter details", "Import images (1)", "Images")
    ]
    timeline(
        s["selection"],
        s["listed"],
        [
            ("select file", s["selected"]),
            ("click check", check),
            ("dispatch upload", upload["start"]),
            ("upload", upload["headers"]),
            ("dispatch preview", preview["start"]),
            ("preview", preview["headers"]),
            ("click enter details", details),
            ("enter details", s["details"]),
            ("confirm ready", s["confirm"]),
            ("click confirm", confirm_click),
            ("submit", confirm["start"]),
            ("receipt", confirm["headers"]),
            ("wait for final refresh", max(r["start"] for r in table)),
            ("refresh to count", s["count"]),
            ("click images", list_click),
            ("row visible", s["listed"]),
        ],
    )
    span("selected to check click", s["selected"], check, "nested")
    span("check click to upload", check, upload["start"], "nested")
    span("preview headers to details click", preview["headers"], details, "nested")
    span("details click to done", details, s["details"], "nested")
    span("confirm ready to click", s["confirm"], confirm_click, "nested")
    span("click to commit", confirm_click, confirm["start"], "nested")
    span("count to list click", s["count"], list_click, "nested")
    span("list click to row", list_click, s["listed"], "nested")
    span("select to row excluding ready intervals", s["selection"], s["listed"] - s["confirm"] + s["details"], "nested")
    span("last list to count", max(r["headers"] for r in table), s["count"], "nested")
    span("last list request to count", max(r["start"] for r in table), s["count"], "nested")
    span("commit response to last list request", confirm["headers"], max(r["start"] for r in table), "nested")
    if detail:
        publication = buckets["_publish_image_batch"][0]
        span("confirm to publication", confirm["start"], publication[0] / 1e6, "cross-clock")
        span("publication to count", publication[1] / 1e6, s["count"], "cross-clock")
        checks = [
            rec[2]
            for rec in aux
            if rec[1] == "sql" and "FROM storage_identity" in rec[3] and s["selection"] <= rec[0] / 1e6 < s["listed"] + 30
        ]
        add("storage identity SQL", sum(checks) / 1e6, len(checks), "overlap")
        add(
            "publication without preparation",
            (publication[1] - publication[0] - sum(r[1] - r[0] for r in buckets["prepare_file"])) / 1e6,
            kind="residual",
        )
    if agent:
        m = read(work, "agent")
        assert len(m["trials"]) == 5 and len({t[3] for t in m["trials"]}) == 5
        assert [c["center"] for c in m["calls"] if "center" in c] == [80, 91, 97, 102, 113]
    for i, prompt in enumerate(prompts):
        stage = ("2.first." if i == 0 else "3.change.") + path
        trial = i
        if agent:
            bg, first, last, g = m["trials"][i]
            operations = m["calls"][first:last]
            a = operations[0]["start"] / 1e6
            result = operations[-1]
            b = result["end"] / 1e6
            assert result["generation"] == g
            if not i:
                add("connect", (m["ready"] - m["start"]) / 1e6, kind="setup")
                add("discover", (m["discovered"] - m["ready"]) / 1e6, kind="setup")
                add("list_canvas", (m["calls"][0]["received"] - m["calls"][0]["start"]) / 1e6, kind="setup")
            for call in operations:
                if call["name"] != "get_preview":
                    add(call["name"], (call["received"] - call["start"]) / 1e6)
            polls = [r for r in operations if r["name"] == "get_preview"]
            refresh = next(r for r in operations if r["name"] == "refresh_preview")
            add("wait until final poll", (result["start"] - refresh["received"]) / 1e6, len(polls) - 1)
            add("unsuccessful poll RTT", sum(p["received"] - p["start"] for p in polls[:-1]) / 1e6, len(polls) - 1, "overlap")
            add("get_preview success", (result["received"] - result["start"]) / 1e6)
            add("base64", (result["decoded"] - result["baseStart"]) / 1e6)
            add("PNG decode", (result["end"] - result["decoded"]) / 1e6)
            add("refresh to decoded", (result["end"] - refresh["start"]) / 1e6, kind="nested")
            add("PNG bytes", result["size"], kind="bytes")
        else:
            f = ui["frames"][i]
            req_render = render[i]
            assert req_render["format"] == "uint8" and req_render["bytes"] == 33313216 and req_render["status"] == 200
            assert [f["width"], f["height"], len(f["strips"])] == [6652, 5008, 20]
            a = s["drag"] if not i else s[f"p{i - 1}"]
            b = f["end"]
            if not i:
                span("drag to source", a, s["dropped"])
                span("add and link", s["dropped"], s["linked"])
                span("graph.add", s["link"][0], s["link"][1], "nested")
                span("node.connect", s["link"][1], s["link"][2], "nested")
                span("toggle readiness", s["linked"], s["trigger"])
                span("trigger to visible", s["trigger"], b, "nested")
                clicks = [t for t, title in ui["clicks"] if t > s["linked"] and "Preview" in title]
                if clicks:
                    span("trigger to click", s["trigger"], clicks[0], "nested")
                assets = [c for c in calls if c["path"].endswith("/assets/1") and a < c["start"] < s["linked"]]
                if assets:
                    span("asset detail HTTP", assets[0]["start"], assets[0]["headers"], "nested")
            span("trigger to POST", s["trigger"] if not i else a, prompt["start"])
            span("prompt to render", prompt["start"], req_render["start"])
            span("render headers", req_render["start"], req_render["headers"])
            span("response body", req_render["headers"], req_render["end"])
            span("bytes to strip", req_render["end"], f["start"])
            span("create image data", f["start"], f["made"])
            put = sum(y - x for x, y in f["strips"])
            add("putImageData", put, len(f["strips"]))
            add("RGBA loop and strip overhead", f["drawn"] - f["made"] - put, len(f["strips"]), "residual")
            span("to RAF1", f["drawn"], f["raf"])
            span("RAF1 to RAF2", f["raf"], f["end"])
            span("render to visible", req_render["start"], b, "nested")
            span("bytes to drawn", req_render["end"], f["drawn"], "nested")
            add("long tasks", sum(d for t, d in ui["tasks"] if a <= t < b), sum(1 for t, d in ui["tasks"] if a <= t < b), "overlap")
        if agent:
            points = [(op["name"], op["received"] / 1e6) for op in operations if op["name"] != "get_preview"]
            points.extend(
                [
                    ("wait until final poll", result["start"] / 1e6),
                    ("get_preview", result["received"] / 1e6),
                    ("parse reply", result["baseStart"] / 1e6),
                    ("base64", result["decoded"] / 1e6),
                    ("PNG decode", b),
                ]
            )
        else:
            points = (
                []
                if i
                else [
                    ("drag to source", s["dropped"]),
                    ("add and link", s["linked"]),
                    ("toggle ready", s["trigger"]),
                    ("click preview", clicks[0]),
                ]
            )
            points.extend(
                [
                    ("dispatch prompt", prompt["start"]),
                    ("prompt response", prompt["headers"]),
                    ("run to render request", req_render["start"]),
                    ("render headers", req_render["headers"]),
                    ("render body", req_render["end"]),
                    ("prepare canvas", f["start"]),
                    ("create image data", f["made"]),
                ]
            )
            for j, (before, after) in enumerate(f["strips"], 1):
                points.extend([(f"fill strip {j}", before), (f"put strip {j}", after)])
            points.extend([("finish draw", f["drawn"]), ("RAF1", f["raf"]), ("RAF2", b)])
        timeline(a, b, points)
        span("total", a, b, "total")
        span("POST headers", prompt["start"], prompt["headers"], "nested")
        graphs = [(x, y) for x, y in ui["graphs"] if a - 2 <= x < b]
        if graphs:
            add("graphToPrompt", sum(y - x for x, y in graphs), len(graphs), "overlap")
        hist = [x for x in calls if x["path"].startswith("/api/history/") and prompt["start"] <= x["start"] < b + 2]
        assert hist
        span("last history RTT", hist[-1]["start"], hist[-1]["headers"], "overlap")
        add("all history RTT", sum(x["headers"] - x["start"] for x in hist), len(hist), "overlap")
        for req_name in ("cache/sync", "api/jobs"):
            hits = [x for x in calls if x["path"].endswith(req_name) and a < x["start"] < b]
            if hits:
                add(req_name, sum(x["headers"] - x["start"] for x in hits), len(hits), "overlap")
        if agent:
            span("history to final poll", hist[-1]["headers"], result["start"] / 1e6, "overlap")
        else:
            span("history to render", hist[-1]["headers"], req_render["start"], "nested")
        overlap("history and gc", hist[-1]["start"], hist[-1]["headers"])
        if agent:
            overlap("fetch and gc", result["start"] / 1e6, result["received"] / 1e6)
            span("history to decoded", hist[-1]["headers"], b, "cross-clock")
            span("POST to history", prompt["start"], hist[-1]["headers"], "nested")
            span("start to POST", a, prompt["start"], "cross-clock")
            add(
                "poll sleep and overhead",
                (result["start"] - refresh["received"] - sum(p["received"] - p["start"] for p in polls[:-1])) / 1e6,
                len(polls) - 1,
                "overlap",
            )
        else:
            span("render HTTP", req_render["start"], req_render["end"], "nested")
            span("draw to RAF2", f["drawn"], b, "nested")
            span("bytes to RAF2", req_render["end"], b, "nested")
            span("POST to history", prompt["start"], hist[-1]["headers"], "nested")
            if not i and clicks:
                span("preview click to POST", clicks[0], prompt["start"], "nested")
        buckets = window(a, b)
        if not detail:
            continue
        assert len(buckets["ImageBridge.run"]) == len(buckets["render_panel"]) == 1
        src = buckets["execute_image"]
        assert len(src) == (1 if i else 2)
        out = src[-1]
        tr = buckets["ImageBridge.run"][0][6]
        done = buckets["PromptQueue.task_done"][0][1] / 1e6
        task_start = buckets["PromptQueue.put"][0][1] / 1e6
        bridge = buckets["ImageBridge.run"][0]
        span("POST to queue", prompt["start"], task_start, "cross-clock")
        span("queue to first execution", task_start, src[0][0] / 1e6, "inside")
        span("last execution to bridge", out[0] / 1e6, bridge[0] / 1e6, "inside")
        if not i:
            span("first execution to result execution", src[0][1] / 1e6, out[0] / 1e6, "inside")
        span("queued to done", task_start, done, "inside")
        span("POST to task done", prompt["start"], done, "cross-clock")
        span("task done to last history start", done, hist[-1]["start"], "cross-clock")
        span("task done to visible", done, b, "cross-clock")
        if agent:
            obs = buckets["observe"][0]
            span("get to observe", result["start"] / 1e6, obs[0] / 1e6, "cross-clock")
            span("observe end to received", obs[1] / 1e6, result["received"] / 1e6, "cross-clock")
            line("Entry.run", "image = ImageContent(", "base64 encode")
        else:
            pix = buckets["render_pixels"][0]
            span("render request to pixel function", req_render["start"], pix[0] / 1e6, "cross-clock")
            span("pixel function to headers", pix[1] / 1e6, req_render["headers"], "cross-clock")
        times = tr["stages"]
        assert len(times) == 4

        def delta(name, start, end):
            add(name, (end - start) / 1e6, kind="inside")

        def t(name, k1, k2, *, tr=tr):
            """Read a timestamp from the captured image trace."""
            delta(name, tr[k1], tr[k2])

        t("serial lock", "start", "lock")
        if not i:
            boot = read(work, "boot")[3]
            t("CLI startup", "start", "ready")
            t("blank create+load", "ready", "loaded")
            t("pyscript to handshake", "loaded", "connected")
            delta("wait for first Python statement", tr["loaded"], boot[0])
            for j, op in enumerate(["stdlib", "sirilpy import", "construct interface", "siril.connect", "probe setup"]):
                delta(op, boot[j], boot[j + 1])
            delta("handshake after trace", boot[-1], tr["connected"])
            delta("source execution", src[0][0], src[0][1])
            line("execute_image", "signature = source_signature", "first source signature", src[:1])
            line("execute_image", "if source_signature", "verify source after read", src[:1])
            line("execute_image", "torch.from_numpy", "source tensor", src[:1])
            line("read_array", "numpy.fromfile", "NPY fromfile")
        t("input view", "prepare", "mapped")
        t("XISF prepare or reuse", "mapped", "send")
        delta("send to worker processing", tr["send"], times[0])
        delta("XISF load", times[0], times[1])
        delta("autostretch command", times[1], times[2])
        delta("TIFF save", times[2], times[3])
        delta("receive", times[3], tr["received"])
        t("TIFF mapping", "map_start", "map_end")
        delta("input exchange", tr["prepare"], times[1])
        delta("output exchange", times[2], tr["end"])
        add("exchange total", (times[1] - tr["prepare"] + tr["end"] - times[2]) / 1e6, kind="inside")
        line("execute_image", "torch.from_numpy", "result tensor", [out])
        line("execute_image", "ref = publish", "publish IMAGE", [out])
        line("execute_image", "data = receipt", "output receipt", [out])
        delta("bridge end to task done", buckets["ImageBridge.run"][0][1], buckets["PromptQueue.task_done"][0][1])
        span("task done to history response", done, hist[-1]["headers"], "cross-clock")
        for match, name in [
            ("~np.isfinite", "finite"),
            ("values -= curve.black", "subtract"),
            ("values /= span", "normalize"),
            ("np.clip(", "clip"),
            ("np.multiply(values, denominator_scale", "denominator mul"),
            ("np.add(", "denominator add"),
            ("np.multiply(values, maximum", "numerator"),
            ("np.divide(", "divide"),
        ]:
            line("_apply_curve", match, name)
        line("FitsSampleScaleProcessor.apply_sample_scale", "astype(np.float64)", "astype float64")
        line("render_panel", "rows[start", "write mapped rows")
        if agent:
            line("render_panel", "Image.fromarray", "resize")
            line("render_panel", "np.rint(np.asarray", "round cast")
        else:
            line("render_panel", "np.rint(", "round")
            line("render_pixels", "frame = PixelFrame(", "pack bytes")


def distribution(pairs):
    vs = sorted(v for n, v in pairs)
    median = stats.median(vs)
    return [
        len(vs),
        sum(n for n, v in pairs),
        round(median, 5),
        min(vs),
        max(vs),
        vs[math.ceil(0.95 * len(vs)) - 1] if len(vs) >= 20 else "",
        round(100 * (max(vs) - min(vs)) / median, 1) if median > 0 else "",
    ]


if __name__ == "__main__":
    out = BASE / "image-atoms"
    labels = sys.argv[1:]
    assert labels and len(set(labels)) == len(labels) and all(s.isalnum() for s in labels)
    orig = fits.getdata(ORIGINAL, ext=0)
    for case in labels:
        collect(case, orig)
    out.mkdir(exist_ok=True)
    save(out, "samples.csv", "case mode flow trial kind metric calls value", rows)
    save(out, "timeline.csv", "case mode flow trial step metric start_ms end_ms duration_ms", timeline_rows)
    save(out, "cases.csv", "case consumer mode chromium original_bytes pixels_bytes", cases)
    save(out, "lines.csv", "case flow trial module function line calls ms statement", source_lines)
    save(out, "sql.csv", "case flow trial verb table calls ms", sql)
    save(out, "files.csv", "case function calls bytes ms", files)
    save(out, "resources.csv", "case group pid executable peak_private last_private cpu_s reads writes read_bytes write_bytes", resources)
    groups = defaultdict(list)
    for _case, mode, stage, _trial, kind, key, n, v in rows:
        groups[mode, stage, kind, key].append((n, v))
    summary = []
    for tag, pairs in sorted(groups.items()):
        summary.append([*tag, *distribution(pairs)])
        if tag[2] == "total":
            print(tag, summary[-1][4:10])
    header = "n calls median min max p95 spread_pct"
    save(out, "summary.csv", "mode flow kind metric " + header, summary)
    by_line = defaultdict(list)
    for _case, stage, _trial, file, name, num, n, ms, code in source_lines:
        by_line[stage, file, name, num, code].append((n, ms))
    save(
        out,
        "lines_summary.csv",
        "flow module function line " + header + " statement",
        ([*tag[:-1], *distribution(pairs), tag[-1]] for tag, pairs in sorted(by_line.items())),
    )
