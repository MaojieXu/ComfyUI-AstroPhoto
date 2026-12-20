"""Run a controlled FITS import or isolate bounded conversion throughput."""

import argparse
import json
import os
import random
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from threading import Event
from unittest.mock import patch

import fitsio
import numpy as np
from astropy.io import fits
from import_profile import Profile
from media_candidates import adapter, write_image
from media_import import memory
from benchmark.support.runtime import InlineRunner

from astrophoto_new.core.config.media import MediaSettings
from astrophoto_new.database import Database
from astrophoto_new.database.schema import create_database
from astrophoto_new.schemas.media import HostDirectorySource, MediaImportInput
from astrophoto_new.services.assets import AssetService, AssetTokens
from astrophoto_new.services.media import MediaRuntime
from astrophoto_new.services.media.imports import generated as publish
from astrophoto_new.services.media.imports.commit import commit
from astrophoto_new.services.media.imports.preview import preview
from astrophoto_new.services.media.receipts import import_receipt
from astrophoto_new.services.media.runner import OperationControl
from astrophoto_new.storage.layout import StorageLayout
from astrophoto_new.storage.media import ManagedMediaFiles


def check(path, pixels):
    with fits.open(path, memmap=False) as hdus:
        assert len(hdus) == 1 and "OBJECT" not in hdus[0].header
        assert hdus[0].data.dtype.name == pixels.dtype.name and np.array_equal(hdus[0].data, pixels)


def batch(root, source, pixels, n, kind, production, profile, workers):
    dbfile = root / "bench.db"
    create_database(dbfile, "bench")
    db = Database(dbfile, instance_id="bench")
    dest = root / ".astrophoto"
    dest.mkdir()
    files = ManagedMediaFiles(StorageLayout(dest))
    settings = MediaSettings(conversion_workers=workers)
    runner = InlineRunner(db, settings)
    svc = MediaRuntime(
        database=db,
        assets=AssetService(db, AssetTokens("test", "bench"), files),
        files=files,
        runner=runner,
        settings=settings,
        runtime_id="test",
    )
    request = MediaImportInput(media_type=kind, source=HostDirectorySource(kind="host_directory", directory=str(source)))
    result = {"kind": kind, "production": production, "count": n, "workers": workers}
    stats = Profile()
    convert = adapter("cfitsio", lambda p: verify(p), {"convert_s": 0})

    def verify(p):
        with stats.span("pixels"):
            check(p, pixels)

    try:
        with (
            memory(result),
            stats.active() if profile else nullcontext(),
            patch.object(publish, "prepare_file", publish.prepare_file if production else convert),
        ):
            start = time.perf_counter()
            with stats.span("preview"):
                plan = preview(svc, request)
                assert plan.allowed, plan.blockers
            with stats.span("submit"):
                op = commit(svc, plan.preview_id, "bench").operation_id
            with stats.span("execute"):
                runner.jobs[op](OperationControl(Event(), Event()))
            with stats.span("receipt"):
                receipt = import_receipt(svc, op)
                assert receipt.status == "completed", str(receipt)[:600]
                assert receipt.created_count == (n if kind == "image" else 1)
                assert svc.assets.get(receipt.created[0].asset_id).file_count == (1 if kind == "image" else n)
            result.update(total=time.perf_counter() - start, **stats.record())
        products = list(dest.rglob("*.fits"))
        assert len(products) == n, len(products)
        for p in products:
            check(p, pixels)
        return result
    finally:
        db.close()


def pool(root, paths, pixels, mode, workers):
    def one(path):
        output = root / path.name
        if mode == "direct":
            fitsio.write(str(output), fitsio.read(str(path)))
        else:
            with output.open("xb") as stream:
                write_image(stream, path, "cfitsio")
        with output.open("r+b") as f:
            os.fsync(f.fileno())

    result = {"kind": mode, "workers": workers, "count": len(paths)}
    with memory(result):
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=workers) as executor:
            for i in range(0, len(paths), workers):
                list(executor.map(one, paths[i : i + workers]))
        result["total"] = time.perf_counter() - start
    for p in paths:
        check(root / p.name, pixels)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--width", type=int, default=6000)
    parser.add_argument("--height", type=int, default=4000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--kinds", nargs="+", choices=["image", "sequence", "pool"], default=["image", "sequence"])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__ or args.output.exists() or min(args.width, args.height, args.count, args.runs) < 1:
        parser.error("Require assertions, positive sizes and a fresh report path")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    rows = []
    rand = random.Random(72)
    with tempfile.TemporaryDirectory(dir=args.output.parent.resolve()) as tmp:
        source = Path(tmp) / "input"
        source.mkdir()
        pixels = np.random.default_rng(20261219).integers(0, 16384, (args.height, args.width), dtype=np.uint16)
        paths = [source / f"light_{i:04d}.fits" for i in range(args.count)]
        for p in paths:
            fits.writeto(p, pixels, header=fits.Header({"OBJECT": "remove"}))
        variants = [(k, 1) for k in args.kinds if k != "pool"]
        if "pool" in args.kinds:
            variants.extend((mode, w) for mode in ["direct", "memory"] for w in (1, 2, 4, 8))
        for r in range(args.runs):
            rand.shuffle(variants)
            for k, w in variants:
                with tempfile.TemporaryDirectory(dir=tmp) as run:
                    row = (
                        batch(Path(run), source, pixels, args.count, k, args.production, args.profile, args.workers)
                        if k in ("image", "sequence")
                        else pool(Path(run), paths, pixels, k, w)
                    )
                    row.update(run=r, width=args.width, height=args.height)
                    rows.append(row)
                    print(k, row["workers"], r, round(row["total"], 3), flush=True)
                    args.output.write_text(json.dumps(rows, indent=2), encoding="utf8")
