"""Single-FITS scenario for the progressive profiler."""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import psutil
from astropy.io import fits

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / ".agents/skills/performance-analysis/scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from perf_resources import Sampler
from perf_tree import cli, read, save
from tests.support.postgres import open_postgres_connection as inspect_library

here = Path(__file__).resolve().parent
root = here.parents[4]
host = root.parents[1]
source = Path(r"C:\Users\Administrator\Desktop\测试数据\NGC 7000\NA Nebula DSW - Hdrz57x600.fit")
name = "fits-import"
direct = False
objectives = {"latency"}
ui = "src/frontend/src/features/assets/composables/useAssetImport"
api = "src/astrophoto/api/routes/media.py"
media = "src/astrophoto/services/media/imports/"


def contract():
    st = source.stat()
    return dict(
        identity=[st.st_size, st.st_mtime_ns, st.st_dev, st.st_ino],
        shape=[1, 5008, 6652, 1],
        dtype="float32",
        pixels="exact",
        end="visible asset row",
    )


def preflight(targets):
    supported = {
        "upload",
        "row",
        "background",
        "details",
        "form",
        "form.render",
        "form.render.fields",
        "background.batch.mkdir",
        "background.batch.preparing",
        "background.batch.register",
        "preview",
        "submit",
        "upload.stream",
        "upload.finish",
        "background.batch",
        "background.complete",
        "background.batch.stage",
        "upload.stream.dispatch",
    }
    if direct:
        supported = {key for key in supported if not key.startswith("upload")}
    if missing := set(targets) - supported:
        raise ValueError(f"Add source boundaries before running: {sorted(missing)}")


def run(folder, expanded):
    launch(folder, source, "direct" if direct else "browser")
    recover(folder, expanded)


def launch(folder, sample, mode, sampler_factory=Sampler):
    work = folder.parent.parent / ("image-" + folder.parent.name + "-" + folder.name)
    if work.exists():
        raise FileExistsError(work)
    save(folder / "work.json", work.name)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["IMPORT_PLAN"] = str(folder / "plan.json")
    if mode == "tune":
        env["ASTROPHOTO_TUNE_PLAN"] = env["IMPORT_PLAN"]
    else:
        env.pop("ASTROPHOTO_TUNE_PLAN", None)
    with (folder / "host.log").open("w", encoding="utf8") as log:
        p = subprocess.Popen(
            [host / ".venv/Scripts/python.exe", "-B", here / "image_host.py", work, "--tree"],
            cwd=root,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    try:
        for _ in range(360):
            if p.poll() is not None:
                raise RuntimeError("Isolated host failed to start")
            try:
                with urllib.request.urlopen("http://127.0.0.1:18193/object_info/AstroPhotoImageSource", timeout=0.5) as response:
                    ready = "AstroPhotoImageSource" in json.load(response)
                pid = json.loads((work / "events.jsonl").read_text(encoding="utf8").splitlines()[0])[2]
                owner = psutil.Process(p.pid)
                if ready and pid in [x.pid for x in [owner, *owner.children(recursive=True)]]:
                    ports = {c.laddr.port for c in psutil.Process(pid).net_connections() if c.status == "LISTEN"}
                    if ports >= {18193, 18769}:
                        break
            except (OSError, IndexError, json.JSONDecodeError):
                pass
            time.sleep(0.25)
        else:
            raise TimeoutError("Isolated host did not become ready")

        script = "image_atoms.mjs" if mode == "tune" else "import_flow.mjs"
        driver = subprocess.Popen(["node", str(here / script), str(work), str(sample), mode], cwd=root, env=env)
        sampler = sampler_factory(pid, driver.pid)
        sampler.thread.start()
        try:
            if driver.wait(timeout=150):
                raise RuntimeError("Browser failed")
        finally:
            if driver.poll() is None:
                driver.terminate()
                driver.wait(timeout=10)
            sampler.finish(folder / "resources.jsonl")
    finally:
        if work.exists() and p.poll() is None:
            (work / "stop").touch()
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p.terminate()
                p.wait(timeout=10)
    if psutil.pid_exists(pid):
        raise RuntimeError("Host still running")


def workspace(folder):
    work = folder.parent.parent / read(folder / "work.json")
    if work.resolve().parent != folder.parent.parent.resolve() or not work.name.startswith("image-"):
        raise ValueError("Invalid isolated workspace")
    return work


def rebuild(folder, expanded):
    work = workspace(folder)
    timeline(folder, work, read(work / "browser.json"), expanded)


def recover(folder, expanded):
    """Reconstruct the import timeline from a completed isolated run."""
    work = workspace(folder)
    browser = read(work / "browser.json")
    uploads = [c for c in browser["calls"] if "/asset-uploads/" in c["path"]]
    if direct and (uploads or browser["resources"] or browser.get("sourceKind") != "host_paths"):
        raise ValueError("Expected host paths without a browser upload")
    data = work / "custom_nodes" / root.name / ".artifact/image-demo/.astrophoto"
    with inspect_library(data) as db:
        count = db.execute("select count(*) from assets").fetchone()[0]
        status = db.execute("select media_operation_status from asset_operations where media_operation_kind='import'").fetchall()
    if count != 1 or status != [("completed",)]:
        raise AssertionError((count, status))
    files = list(data.rglob("*.npy"))
    if len(files) != 1:
        raise AssertionError(files)
    array = np.load(files[0], mmap_mode="r", allow_pickle=False)
    original = fits.getdata(source, ext=0)
    np.testing.assert_array_equal(array[0, :, :, 0], original)

    c = read(folder.parent / "contract.json")
    save(
        folder / "validation.json",
        dict(
            visible=bool(browser["marks"]["row_observed"] and (work / "listed.png").is_file()),
            database=True,
            upload_requests=len(uploads),
            source_kind=browser.get("sourceKind"),
            precision=list(array.shape) == c["shape"] and array.dtype.name == original.dtype.name == c["dtype"],
            source_unchanged=contract() == c,
            shape=array.shape,
            assets=count,
            status=status,
            output_bytes=files[0].stat().st_size,
        ),
    )
    timeline(folder, work, browser, expanded)


def timeline(folder, work, b, expanded):
    events = []
    marks = b["marks"]

    def click(label):
        return next(x["at"] for x in b["clicks"] if x["text"] == label and "type" not in x)

    preview = next(x for x in b["calls"] if x["path"].endswith("/asset-imports/preview"))
    submit = next(x for x in b["calls"] if x["path"].endswith("/asset-imports"))

    def ns(t):
        return round(b["timeOrigin"] * 1e6) + round(t * 1e6)

    def add(key, start, end, kind, loc, status="expandable", **values):
        events.append(dict(id=key, start=ns(start), end=ns(end), type=kind, location=loc, status=status, lane="browser", **values))

    check = click("Check files")
    details = click("Enter details")
    confirm = click("Import images (1)")
    add("select", marks["selection"], marks["selected"], "AUTOMATION", "enter path" if direct else "setInputFiles", "automation")
    add("check", marks["selected"], check, "AUTOMATION", "Check files", "automation")
    if direct:
        add("direct", check, preview["start"], "UI_STATE", ui + "Plan.ts", "atomic")
    else:
        upload = next(x for x in b["calls"] if "/asset-uploads/" in x["path"])
        add("upload", check, upload["end"], "HTTP", api + ":61", transfer_bytes=source.stat().st_size)
        add("switch", upload["end"], preview["start"], "UI_STATE", ui + "Plan.ts")
    add("preview", preview["start"], preview["end"], "HTTP", media + "preview.py")
    ready = b["readiness"]
    add("details", preview["end"], ready["details"], "UI_WAIT", ui + "Plan.ts")
    add("enter_wait", ready["details"], details, "AUTOMATION", "Enter details", "automation")
    add("form", details, ready["confirm"], "UI_RENDER", ui + "Plan.ts:249")
    add("form_wait", ready["confirm"], marks["confirm_ready_observed"], "AUTOMATION", "Import images", "automation")
    add("confirm", marks["confirm_ready_observed"], confirm, "AUTOMATION", "Import images", "automation")
    add("submit", confirm, submit["end"], "HTTP", media + "commit.py")
    add("background", submit["end"], ready["count"], "ASYNC_WAIT", media + "publish.py")
    add("count_wait", ready["count"], marks["count_observed"], "AUTOMATION", "Images", "automation")
    add("expand_wait", marks["count_observed"], marks["expand_click"], "AUTOMATION", "Images", "automation")
    add("row", marks["expand_click"], ready["row"], "UI_RENDER", ui + ".ts")
    add("row_wait", ready["row"], marks["row_observed"], "AUTOMATION", "Images", "automation")
    for key, start, stop in (("details", preview["end"], ready["details"]), ("row", marks["expand_click"], ready["row"])):
        if key in expanded:
            scan = marks.get(key + "Scan")
            if scan is not None:
                add(key + ".render", start, scan, "UI_RENDER", ui + ".ts")
                add(key + ".scan", scan, stop, "PROBE", "MutationObserver", "observer")
            else:
                raise ValueError(f"Missing DOM scan boundary: {key}")
    events.extend(read(work / "project.json"))
    if "background.batch.mkdir" in expanded:
        # ensure_directory is also called during startup and final publication.
        parents = [e for e in events if e["id"] == "background.batch.mkdir"]
        events = [
            e
            for e in events
            if not e["id"].startswith("background.batch.mkdir.")
            or any(p["lane"] == e["lane"] and p["start"] <= e["start"] <= e["end"] <= p["end"] for p in parents)
        ]

    if "upload" in expanded:
        add("upload.prepare", check, upload["start"], "UI_STATE", ui + "Plan.ts", "atomic")
    if "background" in expanded:
        for call in b["calls"]:
            if call["path"].endswith("/assets"):
                add(
                    "background.list",
                    call["start"],
                    call["end"],
                    "HTTP",
                    "src/frontend/src/features/assets/composables/useAssetBrowse.ts:77",
                    "observer",
                )
            if call["path"].endswith("/storage/operations"):
                add("background.operations", call["start"], call["end"], "HTTP", ui + ".ts", "observer")
    if "form" in expanded:
        first = min((c["start"] for c in b["calls"] if "/equipment" in c["path"]), default=ready["confirm"])
        split = min(first, ready["confirm"])
        add("form.render", details, split, "UI_RENDER", ui + "Plan.ts:249")
        if "form.render" in expanded:
            loc = "src/frontend/src/features/assets/components/AssetImportDetails.vue"
            add("form.render.transition", details, marks["formSetup"], "UI_STATE", ui + "Plan.ts:249")
            add("form.render.fields", marks["formSetup"], split, "UI_RENDER", loc)
            if "form.render.fields" in expanded:
                groups = [t for t in marks["groups"] if marks["formSetup"] <= t <= split]
                if len(groups) != 3:
                    raise ValueError(f"Unexpected optional sections: {groups}")
                bounds = [marks["formSetup"], *groups, split]
                for key, a, z in zip(("basic", "equipment", "capture", "advanced"), bounds[:-1], bounds[1:], strict=True):
                    add("form.render.fields." + key, a, z, "UI_RENDER", loc)
        if split < ready["confirm"]:
            add("form.ready", split, ready["confirm"], "UI_RENDER", ui + ".ts", "observer")
        for call in b["calls"]:
            if "/equipment" in call["path"]:
                add(
                    "form." + call["path"].split("/")[-1],
                    call["start"],
                    call["end"],
                    "HTTP",
                    "src/frontend/src/features/assets/services/assetEquipmentOptions.ts",
                    "observer",
                )

    def group(key):
        return [e for e in events if e["id"] == key]

    native = "background.batch.stage.native"
    for operation in group(native):
        if any(
            s["lane"] == operation["lane"] and operation["start"] <= s["start"] <= s["end"] <= operation["end"]
            for s in group(native + ".swap")
        ):
            operation["status"] = "expanded"

    if "upload.stream" in expanded:
        # The route awaits each write before requesting another chunk.
        dispatch = group("upload.stream.dispatch")
        receive = group("upload.stream.receive")
        if len(receive) != len(dispatch) + 1 or sum(e["transfer_bytes"] for e in dispatch) != source.stat().st_size:
            raise ValueError("Incomplete upload trace")
        for e in dispatch + receive:
            e["serial"] = True
    if "upload.stream.dispatch" in expanded:
        for i, (outer, worker, write) in enumerate(
            zip(dispatch, group("upload.stream.dispatch.worker"), group("upload.stream.dispatch.worker.write"), strict=True)
        ):
            if not outer["start"] <= worker["start"] <= write["start"] <= write["end"] <= worker["end"] <= outer["end"]:
                raise ValueError("Worker timing mismatch")
            for e in (outer, worker, write):
                e["link_id"] = i
            for suffix, start, stop in (("submit", outer["start"], worker["start"]), ("resume", worker["end"], outer["end"])):
                events.append(
                    dict(
                        id="upload.stream.dispatch." + suffix,
                        start=start,
                        end=stop,
                        location="src/astrophoto/core/concurrency.py:22",
                        status="unresolved",
                        type="ASYNC_WAIT",
                        lane=outer["lane"],
                        link_id=i,
                    )
                )
    begin = ns(marks["selection"])
    end = ns(marks["row_observed"])
    top = sorted((e for e in events if "." not in e["id"]), key=lambda e: e["start"])
    if any(e["start"] > e["end"] for e in events) or [begin] + [e["end"] for e in top] != [e["start"] for e in top] + [end]:
        raise ValueError("Broken timeline")
    auto = sum(e["end"] - e["start"] for e in top if e["status"] == "automation")
    save(
        folder / "epoch.json",
        dict(
            begin=begin,
            end=end,
            wall_ms=(end - begin) / 1e6,
            automation_ms=auto / 1e6,
            remaining_ms=(end - begin - auto) / 1e6,
            requests=len(b["calls"]),
            clock="browser timeOrigin, host wall clock; cross-process skew unknown",
            sample_interval_ms=10,
            platform=sys.platform,
            python=sys.version,
            conditions=b.get("conditions"),
        ),
    )
    events.sort(key=lambda e: e["start"])
    (folder / "events.jsonl").write_text("".join(json.dumps(dict(e, event=i)) + "\n" for i, e in enumerate(events)), encoding="utf8")


if __name__ == "__main__":
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--direct", action="store_true")
    args, remaining = options.parse_known_args()
    sys.argv[1:] = remaining
    if args.direct:
        name = "fits-direct"
        direct = True
    cli(root, sys.modules[__name__])
