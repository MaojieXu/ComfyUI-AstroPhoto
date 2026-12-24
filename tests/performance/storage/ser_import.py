"""Opt-in SER storage benchmark, isolated from the development host."""

import argparse
import json
import platform
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from threading import Event

import av
import numpy as np
from sqlalchemy import select
from tests.performance.support.postgres import BenchmarkDatabaseManager
from tests.performance.support.runtime import InlineRunner

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.assets import AssetService, AssetTokens
from astrophoto.services.media import MediaRuntime
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.library.layout import StorageLayout
from astrophoto.storage.media import ManagedMediaFiles

from .ser_profile import VideoProfile

HEADER = struct.Struct("<14s7I120sQQ")
CASES = {
    "small": ("mp4", 640, 480, 30),
    "mono": ("ser", 1920, 1080, 120),
    "avi": ("avi", 1280, 720, 60),
    "short": ("mp4", 1920, 1080, 30),
    "long": ("mp4", 1920, 1080, 120),
    "ten": ("mov", 1280, 720, 60),
}


def generate(path, case):
    suffix, w, h, n = CASES[case]
    if suffix == "ser":
        rng = np.random.default_rng(72)
        with path.open("xb") as f:
            f.write(HEADER.pack(b"LUCAM-RECORDER", 0, 8, 0, w, h, 16, n, b"", 0, 0))
            for _ in range(n):
                f.write(rng.integers(0, 65536, (h, w), dtype=np.uint16))
        return
    options = {
        "mp4": ["libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p"],
        "avi": ["ffv1", "-pix_fmt", "gray16le"],
        "mov": ["prores_ks", "-profile:v", "2", "-pix_fmt", "yuv422p10le"],
    }
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size={w}x{h}:rate=30",
            "-frames:v",
            str(n),
            "-c:v",
            *options[suffix],
            str(path),
        ],
        check=True,
    )


def verify(source, output, case):
    suffix, w, h, n = CASES[case]
    rgb = suffix in ("mp4", "mov")
    depth = 8 if suffix == "mp4" else 16
    with output.open("rb") as f:
        assert HEADER.unpack(f.read(178))[:8] == (b"LUCAM-RECORDER", 0, 100 if rgb else 0, 0, w, h, depth, n)
        if suffix == "ser":
            with source.open("rb") as raw:
                raw.seek(178)
                for _ in range(n):
                    assert raw.read(w * h * 2) == f.read(w * h * 2)
        else:
            fmt = {"avi": "gray16le", "mp4": "rgb24", "mov": "rgb48le"}[suffix]
            with av.open(str(source)) as video:
                count = 0
                for frame in video.decode(video=0):
                    pixels = frame.to_ndarray(format=fmt)
                    assert f.read(pixels.nbytes) == pixels.tobytes()
                    count += 1
                assert count == n
        assert not f.read(1)


def run(root, source, case, plain):
    """Run the isolated SER import benchmark."""
    db = BenchmarkDatabaseManager()
    storage = root / ".astrophoto"
    storage.mkdir()
    files = ManagedMediaFiles(StorageLayout(storage))
    runner = InlineRunner(db, RuntimeMediaSettings())
    service = MediaRuntime(
        database=db,
        assets=AssetService(db, AssetTokens("test", "bench"), files),
        files=files,
        runner=runner,
        settings=runner.settings,
        runtime_id="test",
    )
    request = MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=[str(source)]))
    stats = VideoProfile()
    from contextlib import nullcontext

    try:
        with stats.active() if not plain else nullcontext(), stats.sample():
            cpu = time.process_time()
            start = time.perf_counter()
            with stats.span("preview"):
                plan = preview(service, request)
                assert plan.allowed and plan.items[0].action == "to_ser", plan.blockers
            with stats.span("submit"):
                op = commit(service, plan.preview_id, "benchmark").operation_id
            with stats.span("execute"):
                runner.jobs[op](OperationControl(Event(), Event()))
            with stats.span("receipt"):
                r = import_receipt(service, op)
                assert r.status == "completed" and r.created_count == 1, repr(r)[:500]
                asset = service.assets.get(r.created[0].asset_id)
                assert asset.file_count == 1 and asset.media_type == "video"
            elapsed = time.perf_counter() - start
            cpu = time.process_time() - cpu
        with db.open_read_session() as session:
            file = session.scalars(select(ManagedFileRecord)).one()
            final = files.asset_directory("video", asset.name) / file.managed_file_stored_filename
            verify(source, final, case)
            assert file.managed_file_size_bytes == final.stat().st_size
            return dict(
                **stats.metrics(),
                case=case,
                plain=plain,
                total=elapsed,
                cpu=cpu,
                input_bytes=source.stat().st_size,
                output_bytes=file.managed_file_size_bytes,
                fps=CASES[case][-1] / elapsed,
            )
    finally:
        db.close_benchmark_database()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--plain", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    path = args.output.resolve()
    if not __debug__ or args.runs < 1 or path.exists():
        parser.error("Require assertions, positive runs and a fresh output path")
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        root = Path(tmp)
        if args.child:
            row = run(root, args.child, args.cases[0], args.plain)
            path.write_text(json.dumps(row), encoding="utf8")
            return
        result = dict(
            os=platform.platform(),
            cpu=platform.processor(),
            python=platform.python_version(),
            av=av.__version__,
            numpy=np.__version__,
            cases=CASES,
            runs=args.runs,
            rows=[],
        )
        for case in args.cases:
            source = root / (case + "." + CASES[case][0])
            generate(source, case)
            for trial in range(args.runs + 1):
                output = root / f"{case}-{trial}.json"
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tests.performance.storage.ser_import",
                        "--child",
                        str(source),
                        "--cases",
                        case,
                        "--output",
                        str(output),
                        *(["--plain"] if trial == 0 else []),
                    ],
                    check=True,
                )
                row = json.loads(output.read_text(encoding="utf8"))
                result["rows"].append(row)
                path.write_text(json.dumps(result, indent=2), encoding="utf8")
                print(case, trial, round(row["total"], 3), round((row["peak"] - row["rss_start"]) / 2**20, 1), flush=True)
            source.unlink()


if __name__ == "__main__":
    main()
