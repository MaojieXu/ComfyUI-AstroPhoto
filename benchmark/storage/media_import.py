"""Run opt-in media benchmarks using a fresh library per observation."""

import argparse
import json
import platform
import random
import statistics
import tempfile
import time
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

import numpy as np
import psutil
from astropy.io import fits
from media_candidates import adapter
from media_samples import HEADER, samples
from PIL import Image
from sqlalchemy import select
from benchmark.support.runtime import InlineRunner

from astrophoto_new.core.config.media import MediaSettings
from astrophoto_new.database import Database
from astrophoto_new.database.models import ManagedFile
from astrophoto_new.database.schema import create_database
from astrophoto_new.schemas.media import HostPathsSource, MediaImportInput
from astrophoto_new.services.assets import AssetService, AssetTokens
from astrophoto_new.services.media import MediaRuntime
from astrophoto_new.services.media.imports import generated as publish
from astrophoto_new.services.media.imports.commit import commit
from astrophoto_new.services.media.imports.preview import preview
from astrophoto_new.services.media.receipts import import_receipt
from astrophoto_new.services.media.runner import OperationControl
from astrophoto_new.storage.layout import StorageLayout
from astrophoto_new.storage.media import ManagedMediaFiles

CASES = {
    "mono.fits": ["temp", "astropy", "cfitsio"],
    "mono.tiff": ["temp", "astropy", "cfitsio", "current"],
    "mono.png": ["temp", "astropy", "cfitsio", "current"],
    "color.jpg": ["temp", "astropy", "cfitsio", "current"],
    "mosaic.dng": ["temp", "astropy", "cfitsio"],
    "mono.ser": ["bytes", "buffer"],
    "rgb.mp4": ["default", "auto"],
}


def verifier(path, mono, rgb, n):
    h, w = mono.shape
    if path.suffix in {".ser", ".mp4"}:
        h, w = h // 4, w // 4
        color = path.suffix == ".mp4"
        expected = (rgb if color else mono)[:h, :w].copy()

        def video(p):
            with p.open("rb") as f:
                header = HEADER.unpack(f.read(178))
                assert header[:8] == (b"LUCAM-RECORDER", 0, 100 if color else 0, 0, w, h, 8 if color else 16, n)
                for i in range(n):
                    expected.flat[0] = i % 256 if color else i
                    assert f.read(expected.nbytes) == expected.tobytes(), f"Frame {i} differs"
                assert not f.read(1)

        return video
    expected = mono
    if path.suffix == ".jpg":
        with Image.open(path) as im:
            expected = np.moveaxis(np.array(im), -1, 0)

    def image(p):
        with fits.open(p, memmap=False) as hdus:
            assert len(hdus) == 1 and "OBJECT" not in hdus[0].header
            a = hdus[0].data
            assert a.dtype.name == expected.dtype.name and np.array_equal(a, expected)

    return image


@contextmanager
def memory(stats):
    process = psutil.Process()
    stop = Event()
    start = process.memory_info().rss
    samples = [start]

    def sample():
        while not stop.wait(0.01):
            samples.append(process.memory_info().rss)

    thread = Thread(target=sample)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
        stats.update(rss_start=start, rss_peak=max(samples))


def measure(folder, path, method, verify):
    root = folder / ".astrophoto"
    root.mkdir()
    dbfile = folder / "temp.db"
    create_database(dbfile, "bench")
    db = Database(dbfile, instance_id="bench")
    files = ManagedMediaFiles(StorageLayout(root))
    runner = InlineRunner(db, MediaSettings())
    service = MediaRuntime(
        database=db,
        assets=AssetService(db, AssetTokens("test", "bench"), files),
        files=files,
        runner=runner,
        settings=runner.settings,
        runtime_id="test",
    )
    stats = {"convert_s": 0.0}
    kind = "video" if path.suffix in {".mp4", ".ser"} else "image"
    request = MediaImportInput(media_type=kind, source=HostPathsSource(kind="host_paths", paths=[str(path)]))
    current = method == "current"
    prepare = publish.prepare_file if current else adapter(method, verify, stats)
    try:
        with (
            patch.object(publish, "prepare_file", prepare),
            memory(stats),
        ):
            cpu = time.process_time()
            start = time.perf_counter()
            plan = preview(service, request)
            assert plan.allowed, plan.blockers
            accepted = commit(service, plan.preview_id, "bench")
            runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
            receipt = import_receipt(service, accepted.operation_id)
            assert receipt.status == "completed" and receipt.created_count == 1, repr(receipt)[:600]
            detail = service.assets.get(receipt.created[0].asset_id)
            assert detail.file_count == 1
            stats.update(total_s=time.perf_counter() - start, cpu_s=time.process_time() - cpu)
        with db.read() as session:
            row = session.scalars(select(ManagedFile)).one()
            product = files.asset_directory(kind, detail.name) / row.stored_filename
            assert product.suffix == (".ser" if kind == "video" else ".fits")
            verify(product)
            assert product.stat().st_size == row.size_bytes
            stats.update(output_bytes=row.size_bytes, input_bytes=path.stat().st_size)
        if current:
            stats["convert_s"] = None
        return stats
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--width", type=int, default=3072)
    parser.add_argument("--height", type=int, default=2048)
    parser.add_argument("--frames", type=int, default=64)
    parser.add_argument("--cases", nargs="+", choices=list(CASES), default=list(CASES))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--extended", action="store_true", help="Include imagecodecs and omit reference/temp baselines")
    args = parser.parse_args()
    if not __debug__ or min(args.runs, args.frames) < 1 or args.frames > 10000 or any(v < 256 or v % 8 for v in (args.width, args.height)):
        parser.error("Enable assertions; use positive runs, 1..10000 frames and dimensions >=256 divisible by 8")
    if args.output.exists():
        parser.error("Choose a new report filename")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    variants = {k: [v for v in methods if not args.extended or v not in ("temp", "current")] for k, methods in CASES.items()}
    if args.extended:
        for k in ("mono.png", "color.jpg"):
            variants[k].append("imagecodecs")
    result = {
        "config": vars(args).copy(),
        "python": platform.python_version(),
        "os": platform.platform(),
        "cpu": platform.processor(),
        "ram": psutil.virtual_memory().total,
        "versions": {k: version(k) for k in ["numpy", "av", "rawpy", "astropy", "fitsio", "Pillow", "tifffile"]},
        "rows": [],
    }
    failed = set()
    if args.extended:
        result["versions"]["imagecodecs"] = version("imagecodecs")
    rng = random.Random(72)
    with tempfile.TemporaryDirectory(dir=args.output.parent.resolve()) as tmp:
        root = Path(tmp)
        mono, rgb = samples(root, args.width, args.height, args.frames)
        for case in args.cases:
            path = root / case
            verify = verifier(path, mono, rgb, args.frames)
            for trial in range(args.runs + 1):
                for method in rng.sample(variants[case], len(variants[case])):
                    if (case, method) in failed:
                        continue
                    row = {"case": case, "method": method, "trial": trial}
                    with tempfile.TemporaryDirectory(dir=root) as work:
                        try:
                            row.update(measure(Path(work), path, method, verify))
                        except Exception as exc:
                            failed.add((case, method))
                            row["error"] = repr(exc)
                            print(case, method, row["error"], flush=True)
                    result["rows"].append(row)
                    args.output.write_text(json.dumps(result, indent=2, default=str), encoding="utf8")
            for method in variants[case]:
                rows = [r for r in result["rows"] if r["case"] == case and r["method"] == method and r["trial"] and "error" not in r]
                if len(rows) == args.runs:
                    print(
                        case,
                        method,
                        *[
                            round(statistics.median(r[k] for r in rows) * 1000, 2) if rows[0][k] is not None else "-"
                            for k in ("total_s", "convert_s", "cpu_s")
                        ],
                        flush=True,
                    )
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
