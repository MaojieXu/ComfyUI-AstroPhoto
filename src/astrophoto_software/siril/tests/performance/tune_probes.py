"""Keep the measured output alive until after the browser finishes."""

import json
import os
import time
from pathlib import Path

import numpy as np

results = []
panels = []
layout = []
frames = []
packing = []
publication = []
parallel = []
origin = time.time_ns() - time.perf_counter_ns()


def capture(trace, target, result):
    results.append((trace, target, result if len(results) else None))


def flush(work):
    if frames:
        (work / "pixels.bin").write_bytes(frames[-1])
        (work / "layout.json").write_text(json.dumps(layout))
    (work / "panels.json").write_text(json.dumps(panels), encoding="utf8")
    if packing:
        (work / "packing.json").write_text(json.dumps(packing), encoding="utf8")
    if publication:
        (work / "publication.json").write_text(json.dumps(publication), encoding="utf8")
    if parallel:
        (work / "parallel.json").write_text(json.dumps(parallel), encoding="utf8")
    (work / "bridge.json").write_text(json.dumps([origin, [(t, v) for t, v, _ in results]]), encoding="utf8")
    if len(results) == 2:
        np.save(work / "output.npy", results[-1][2], allow_pickle=False)


def inject(file, needle, replacement):
    source = file.read_text(encoding="utf8")
    if source.count(needle) != 1:
        raise ValueError(needle)
    code = source.replace(needle, replacement)
    compile(code, str(file), "exec")
    file.write_text(code, encoding="utf8")


def install(plugin: Path, work):
    """Install timing hooks for the tuning workflow."""
    plan = json.loads(Path(os.environ["ASTROPHOTO_TUNE_PLAN"]).read_text())["expanded"]
    if "render" in plan:
        display = plugin / "src/astrophoto/services/nodes/preview/display.py"
        inject(
            display,
            "            if isinstance(hdu, MatrixFrame):",
            "            import time, tune_probes\n            _start = time.time_ns()\n            if isinstance(hdu, MatrixFrame):",
        )
        inject(
            display,
            "        finally:\n            del planes, hdu.data\n    if matrix and viewport",
            "            _stop = time.time_ns()\n        finally:\n            del planes, hdu.data\n    if matrix and viewport",
        )
        inject(
            display,
            "    return frame, independent",
            "    tune_probes.panels.append([_start,_stop,time.time_ns()])\n    return frame, independent",
        )
    bridge = plugin / "src/astrophoto_software/siril/adapter/image_bridge.py"
    if "compute.after" in plan:
        image = plugin / "src/astrophoto/host/nodes/image.py"
        for statement in (
            "output = torch.from_numpy(pixels)",
            "checkpoint()\n        info = ResultInfo(",
            "ref = publish(",
            "data = receipt(",
            "return io.NodeOutput(",
        ):
            anchor = "        " + statement
            setup = "        import tune_probes\n" if statement.startswith("output") else ""
            inject(image, anchor, setup + "        tune_probes.publication.append(tune_probes.time.perf_counter_ns())\n" + anchor)
    if "render.server" in plan:
        inject(display, "    frame = PixelFrame(", "    tune_probes.packing.append(time.time_ns())\n    frame = PixelFrame(")
    if "render.server.panel" in plan:
        stretch = display.with_name("stretch.py")
        if "compute.after" in plan:
            for anchor in ("            with ThreadPoolExecutor(max_workers=4) as pool:", "                list(pool.map(_linear_bytes,"):
                indent = anchor[: len(anchor) - len(anchor.lstrip())]
                inject(stretch, anchor, indent + "tune_probes.parallel.append(time.time_ns())\n" + anchor)
            anchor = "                list(pool.map(_linear_bytes, np.array_split(packed, 4), np.array_split(output, 4)))"
            inject(
                stretch,
                anchor,
                anchor
                + "\n                tune_probes.parallel.append(time.time_ns())\n            tune_probes.parallel.append(time.time_ns())",
            )
        inject(stretch, "    output = np.empty", "    import time, tune_probes\n    output = np.empty")
        allocation = "    output = np.empty((size[1], size[0], channels), dtype=np.uint8 if byte_pixels else np.uint16)"
        inject(
            stretch,
            allocation,
            allocation + "\n    tune_probes.layout.append([time.time_ns(), curves == (LINEAR,), samples.scale, samples.zero])",
        )
    if "render" in plan:
        inject(
            display,
            "    return frame, independent",
            "    if len(tune_probes.panels)==2:\n        tune_probes.frames.append(frame.data)\n    return frame, independent",
        )
    inject(
        bridge,
        "            return result",
        "            from tune_probes import capture\n            capture(self.trace, targetbg, result)\n            return result",
    )
    if variant := json.loads(Path(os.environ["ASTROPHOTO_TUNE_PLAN"]).read_text()).get("architecture"):
        from architecture_probe import configure

        configure(bridge, work, variant)
