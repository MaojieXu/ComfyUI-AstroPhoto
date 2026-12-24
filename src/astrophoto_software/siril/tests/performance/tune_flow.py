"""One real target background edit on a warm RGB preview."""

import json
import subprocess
import sys

import numpy as np
from astropy.io import fits
from import_flow import here, launch, root, workspace
from perf_tree import cli, read, save
from PIL import Image
from tests.support.postgres import open_postgres_connection as inspect_library

name = "siril-rgb-tune"
objectives = {"latency"}
source = root / ".artifact/dev-home/.astrophoto/storage/images/NGC7000_RGB/result.fits"
shape = [1, 5008, 6652, 3]


def contract():
    s = source.stat()
    return dict(
        identity=[s.st_size, s.st_mtime_ns, s.st_dev, s.st_ino],
        shape=shape,
        dtype="float32",
        target=[0.25, 0.29],
        end="second animation frame after final canvas write",
    )


def preflight(expanded):
    supported = {
        "compute",
        "render",
        "compute.bridge",
        "render.server",
        "paint",
        "compute.bridge.worker",
        "compute.bridge.return",
        "compute.after",
        "render.server.panel",
        "render.receive",
    }
    if missing := set(expanded) - supported:
        raise ValueError(sorted(missing))
    subprocess.run(["node", "--check", here / "image_atoms.mjs"], check=True)


def run(folder, expanded):
    launch(folder, source, "tune")
    recover(folder, expanded)


def recover(folder, expanded):
    """Reconstruct one warm parameter change from the recorded trace."""
    work = workspace(folder)
    b = read(work / "browser.json")
    origin, calls = read(work / "bridge.json")
    (cold, initial), (trace, target) = calls
    c = read(folder.parent / "contract.json")
    t = b["timing"]
    if [initial, target] != c["target"] or t["previous"] != initial or trace["seq"] != 2 or cold["pid"] != trace["pid"]:
        raise ValueError("Expected a single warm edit")
    first, frame = t["frames"]
    start, end = t["edit"], frame["end"]
    requests = [x for x in t["calls"] if start <= x["start"] <= end]
    (prompt,) = [x for x in requests if x["path"].endswith("/prompt")]
    (render,) = [x for x in requests if x["path"].endswith("nodes/render")]
    height, width = frame["height"], frame["width"]
    if b["errors"] or first["end"] > start or render["status"] != 200 or prompt["status"] != 200:
        raise ValueError((b["errors"], render))
    if not (0 < height <= shape[1] and 0 < width <= shape[2]) or render["bytes"] != width * height * shape[3]:
        raise ValueError("Wrong display dimensions")
    reduced = [height, width] != shape[1:3]
    if reduced and render.get("original") != shape[1:3]:
        raise ValueError("Wrong original dimensions")
    if canvas := b["steps"].get("canvas"):
        if canvas != dict(components=render["bytes"], different=0, max=0, alpha=0):
            raise ValueError("Canvas changed display pixels")
    data = work / "custom_nodes" / root.name / ".artifact/image-demo/.astrophoto"
    with inspect_library(data) as db:
        count = db.execute("select count(*) from assets").fetchone()[0]
        status = db.execute("select media_operation_status from asset_operations where media_operation_kind='import'").fetchall()

    (matrix,) = data.rglob("*.npy")
    raw = np.load(matrix, mmap_mode="r")
    out = np.load(work / "output.npy", mmap_mode="r")
    if list(out.shape) != shape or raw.dtype != out.dtype or out.dtype != np.float32:
        raise ValueError("Wrong IMAGE")
    base = folder.parent / "epoch-000"
    if ref := read(folder.parent / "state.json").get("baseline"):
        base = folder.parent.parent / ref["name"] / f"epoch-{ref['epoch']:03d}"
    reference = np.load(workspace(base) / "output.npy", mmap_mode="r")
    with fits.open(source, memmap=True) as hdus:
        for i in range(0, shape[1], 128):
            rows = slice(i, i + 128)
            np.testing.assert_array_equal(raw[0, rows], hdus[0].data[:, rows].transpose(1, 2, 0))
            np.testing.assert_array_equal(out[0, rows], reference[0, rows])
    if np.array_equal(raw, out) or not np.isfinite(out).all():
        raise ValueError("Invalid stretch")
    save(
        folder / "validation.json",
        dict(
            visible=(work / "last.png").exists(),
            display_shape=[height, width, shape[3]],
            precision=True,
            database=count == 1 and status == [("completed",)],
            source_unchanged=contract() == c,
            shape=shape,
            assets=count,
            status=status,
            output_bytes=out.nbytes,
            format=render["format"],
            center=b["steps"]["centervalue"],
        ),
    )
    events = []

    def ns(ms):
        return round(ms * 1e6)

    def add(key, a, z, kind, loc, status="expandable"):
        if z < a:
            raise ValueError((key, a, z))
        events.append(dict(id=key, start=a, end=z, type=kind, location=loc, status=status))

    ui = "src/frontend/src"
    preview = "src/astrophoto/services/nodes/preview"
    add("edit", ns(start), ns(prompt["start"]), "UI", ui)
    add("compute", ns(prompt["start"]), ns(render["start"]), "EXEC", "src/astrophoto/host/nodes/image.py")
    add("render", ns(render["start"]), ns(render["end"]), "HTTP", preview)
    add("paint", ns(render["end"]), ns(frame["drawn"]), "UI", ui)
    add("frames", ns(frame["drawn"]), ns(end), "RAF", ui, "external")
    bridge = "src/astrophoto_software/siril/adapter/image_bridge.py"
    if "compute" in expanded:
        a, z = origin + trace["start"], origin + trace["end"]
        add("compute.before", ns(prompt["start"]), a, "QUEUE", ui)
        add("compute.bridge", a, z, "EXCHANGE", bridge)
        add("compute.after", z, ns(render["start"]), "RESULT", ui)
    if "compute.after" in expanded:
        host = "src/astrophoto/host/nodes/image.py"
        marks = [origin + value for value in read(work / "publication.json")[-5:]]
        bounds = [origin + trace["end"], *marks, ns(render["start"])]
        for name, left, right in zip(
            ("check", "tensor", "info", "publish", "receipt", "until_render"), bounds[:-1], bounds[1:], strict=True
        ):
            status = {"tensor": "external", "until_render": "unresolved"}.get(name, "expandable")
            add("compute.after." + name, left, right, "RESULT", ui if name == "until_render" else host, status)
    if "render" in expanded:
        add("render.server", ns(render["start"]), ns(render["headers"]), "HTTP", preview)
        add("render.receive", ns(render["headers"]), ns(render["end"]), "TRANSFER", ui)
    if "compute.bridge" in expanded:
        for key, left, right, kind, status in (
            ("prepare", "start", "mapped", "IPC", "expandable"),
            ("input", "mapped", "send", "XISF", "external"),
            ("worker", "send", "received", "IPC", "expandable"),
            ("return", "received", "end", "MAP", "expandable"),
        ):
            add("compute.bridge." + key, origin + trace[left], origin + trace[right], kind, bridge, status)
    if "render.server" in expanded:
        a, z, w = read(work / "panels.json")[-1]
        add("render.server.before", ns(render["start"]), a, "HTTP", preview)
        add("render.server.panel", a, z, "MAP", preview + "/stretch.py")
        if (work / "packing.json").exists():
            packing = read(work / "packing.json")[-1]
            add("render.server.release", z, packing, "RELEASE", preview + "/display.py", "atomic")
            z = packing
        add("render.server.pack", z, w, "PACK", preview + "/display.py")
        add("render.server.headers", w, ns(render["headers"]), "HTTP", preview)
    if "paint" in expanded:
        canvas = ui + "/shared/components/image/PixelCanvas.vue"
        add("paint.prepare", ns(render["end"]), ns(frame["start"]), "UI", canvas)
        add("paint.allocate", ns(frame["start"]), ns(frame["made"]), "ALLOC", canvas, "external")
        last = frame["made"]
        for a, z in frame["strips"]:
            add("paint.convert", ns(last), ns(a), "RGBA", canvas, "atomic")
            add("paint.put", ns(a), ns(z), "CANVAS", canvas, "external")
            last = z
    if "compute.bridge.worker" in expanded:
        bounds = [trace["send"], *trace["stages"], trace["received"]]
        labels = ("send", "load", "algorithm", "save", "reply")
        for key, left, r in zip(labels, bounds[:-1], bounds[1:], strict=True):
            add(
                "compute.bridge.worker." + key,
                origin + left,
                origin + r,
                "SIRIL",
                "src/astrophoto_software/siril/adapter/image_worker.py",
                "external",
            )
    if "compute.bridge.return" in expanded:
        keys = ["received", "map_start", "map_end", "end"]
        for key, left, r in zip(["check", "mapping", "finish"], keys[:-1], keys[1:], strict=True):
            add(
                "compute.bridge.return." + key,
                origin + trace[left],
                origin + trace[r],
                "MAP",
                bridge,
                "external" if key == "mapping" else "atomic",
            )
    if "render.server.panel" in expanded:
        split = read(work / "layout.json")[-1][0]
        add("render.server.panel.allocate", read(work / "panels.json")[-1][0], split, "ALLOC", preview, "external")
        end_panel = read(work / "panels.json")[-1][1]
        if (work / "parallel.json").exists():
            bounds = [split, *read(work / "parallel.json")[-4:], end_panel]
            for name, left, right in zip(("layout", "pool", "map", "join", "finish"), bounds[:-1], bounds[1:], strict=True):
                add("render.server.panel." + name, left, right, "MAP", preview + "/stretch.py", "expandable" if name == "map" else "atomic")
        else:
            add("render.server.panel.map", split, end_panel, "MAP", preview + "/stretch.py")
        pixels = np.memmap(work / "pixels.bin", dtype=np.uint8, mode="r")
        if pixels.size != render["bytes"]:
            raise ValueError("Missing pixels")
        if reduced:
            expected_rgb = np.empty(shape[1:], dtype=np.uint8)
            for i in range(0, shape[1], 128):
                rows = slice(i, i + 128)
                expected_rgb[rows] = np.rint(np.clip(out[0, rows].astype(np.float64), 0, 1) * 255)
            scaled = Image.fromarray(expected_rgb).resize((width, height), Image.Resampling.BOX)
            np.testing.assert_array_equal(pixels.reshape(height, width, 3), np.asarray(scaled))
        elif ref:
            np.testing.assert_array_equal(pixels, np.memmap(workspace(base) / "pixels.bin", dtype=np.uint8, mode="r"))
        else:
            rgb = pixels.reshape(shape)
            for i in range(0, shape[1], 128):
                rows = slice(i, i + 128)
                expected = np.rint(np.clip(out[0, rows].astype(np.float64), 0, 1) * 255)
                np.testing.assert_array_equal(rgb[0, rows], expected)
    if "render.receive" in expanded:
        add("render.receive.dispatch", ns(render["headers"]), ns(render["read"]), "UI", ui)
        add("render.receive.buffer", ns(render["read"]), ns(render["end"]), "TRANSFER", ui, "external")
    save(
        folder / "epoch.json",
        dict(
            begin=ns(start),
            end=ns(end),
            wall_ms=end - start,
            automation_ms=0,
            remaining_ms=end - start,
            requests=len(requests),
            conditions=dict(browser=b["version"], format=render["format"]),
            platform=sys.platform,
            python=sys.version,
            sample_interval_ms=10,
        ),
    )
    (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf8")


if __name__ == "__main__":
    cli(root, sys.modules[__name__])
