"""Detailed production FITS import benchmark for V01-V12."""

from __future__ import annotations

import tempfile
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.io import fits
from sqlalchemy import select
from tests.performance.support.media import create_media, import_inline
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.media import MediaRuntime


def _variants(context: ScenarioContext) -> list[tuple[str, str, int, int]]:
    params = context.scale_parameters
    if context.mode == "trace":
        return [
            ("image-parallel", "image", int(params["workers"]), int(params["checkpoint"])),
            ("sequence-parallel", "sequence", int(params["workers"]), int(params["checkpoint"])),
        ]
    variants = [
        ("image-serial", "image", 1, int(params["checkpoint"])),
        ("image-parallel", "image", int(params["workers"]), int(params["checkpoint"])),
        ("sequence-serial", "sequence", 1, int(params["checkpoint"])),
        ("sequence-parallel", "sequence", int(params["workers"]), int(params["checkpoint"])),
    ]
    if context.scale != "large":
        for window in params["checkpoints"]:
            if int(window) != int(params["checkpoint"]):
                variants.append((f"sequence-window-{int(window)}", "sequence", int(params["workers"]), int(window)))
    return variants


def _datasets(root: Path, count: int, width: int, height: int, seed: int) -> tuple[list[Path], dict[str, int], int]:
    source_dir = root / "sources"
    source_dir.mkdir(parents=True)
    paths: list[Path] = []
    values: dict[str, int] = {}
    rng = np.random.default_rng(seed)
    for index in range(count):
        value = int(rng.integers(0, 60_000))
        pixels = np.full((height, width), value, dtype=np.uint16)
        path = source_dir / f"frame_{index:05d}.fits"
        fits.writeto(path, pixels, header=fits.Header({"OBJECT": "remove"}), overwrite=True)
        paths.append(path)
        values[path.name] = value
    paths.sort(key=lambda item: item.name)
    return paths, values, sum(path.stat().st_size for path in paths)


def _assert_products(
    database: DatabaseTransactionManager,
    runtime: MediaRuntime,
    storage_root: Path,
    *,
    kind: str,
    expected: dict[str, int],
    width: int,
    height: int,
) -> None:
    products = sorted(storage_root.rglob("*.fits"))
    assert len(products) == len(expected), (len(products), len(expected))
    with database.open_read_session() as session:
        rows = list(
            (
                asset.media_asset_id,
                asset.asset_media_type,
                asset.media_asset_name,
                managed.managed_file_position,
                managed.managed_file_original_filename,
                managed.managed_file_stored_filename,
                managed.managed_file_format,
                managed.image_width_pixels,
                managed.image_height_pixels,
                managed.image_channel_count,
                managed.managed_file_bit_depth,
                managed.managed_file_sample_type,
            )
            for asset, managed in session.execute(
                select(MediaAssetRecord, ManagedFileRecord)
                .join(ManagedFileRecord, ManagedFileRecord.media_asset_id == MediaAssetRecord.media_asset_id)
                .order_by(MediaAssetRecord.media_asset_id, ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
            )
        )
    assert len(rows) == len(expected), (len(rows), len(expected))
    if kind == "sequence":
        assert len({row[0] for row in rows}) == 1
        assert [row[4] for row in rows] == sorted(expected)
        assert [row[3] for row in rows] == list(range(len(expected)))
    else:
        assert len({row[0] for row in rows}) == len(expected)
        assert all(row[3] == 0 for row in rows)
        assert {row[4] for row in rows} == set(expected)
    for (
        asset_id,
        media_type,
        asset_name,
        _position,
        original,
        stored,
        file_format,
        file_width,
        file_height,
        channels,
        bit_depth,
        sample_type,
    ) in rows:
        del asset_id
        assert file_format == "fits"
        assert file_width == width and file_height == height
        assert channels == 1 and bit_depth == 16 and sample_type == "uint16"
        relative = runtime.files.asset_relative_key(media_type, asset_name, stored)
        path = runtime.files.managed_path(relative)
        with fits.open(path, memmap=False) as hdus:
            assert len(hdus) == 1 and "OBJECT" not in hdus[0].header
            assert hdus[0].data.dtype == np.uint16
            assert hdus[0].data.shape == (height, width)
            assert np.all(hdus[0].data == expected[original]), original


def _require_plan(plan, count: int) -> None:
    if not plan.allowed or plan.total != count:
        raise AssertionError((plan.blockers, plan.total, count))


def run(context: ScenarioContext) -> None:
    params = context.scale_parameters
    count = int(params["count"])
    width = int(params["width"])
    height = int(params["height"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fits-bench-dataset-", dir=artifact_root) as dataset_temp:
        dataset_root = Path(dataset_temp)
        paths, expected, input_bytes = _datasets(dataset_root, count, width, height, context.seed)
        source_stats = {path.name: (path.stat().st_size, path.stat().st_mtime_ns) for path in paths}
        source_values = [str(path) for path in paths]
        for label, kind, workers, checkpoint in _variants(context):
            for index in range(context.warmup + context.runs):
                warmup = index < context.warmup
                with tempfile.TemporaryDirectory(prefix="fits-bench-run-", dir=artifact_root) as run_temp:
                    root = Path(run_temp)
                    media = create_media(
                        root,
                        workers=workers,
                        checkpoint=checkpoint,
                    )
                    database = media.database
                    runtime = media.runtime
                    storage_root = media.storage_root
                    trial = context.trial(
                        label,
                        index,
                        warmup=warmup,
                        load={
                            "count": count,
                            "width": width,
                            "height": height,
                            "media_type": kind,
                            "workers": workers,
                            "checkpoint": checkpoint,
                            "input_bytes": input_bytes,
                        },
                        database=database,
                    )
                    phase: dict[str, int | float] = {"input_bytes": input_bytes}
                    try:
                        request = MediaImportInput(
                            media_type=kind,
                            source=HostPathsSource(kind="host_paths", paths=source_values),
                        )

                        def operation(
                            *, index=index, label=label, media=media, phase=phase, request=request, storage_root=storage_root, trial=trial
                        ):
                            """Run the FITS import operation with the current case's inputs."""
                            profiler = trial.profiler
                            span = profiler.span("scenario.total", category="scenario") if profiler is not None else nullcontext()
                            with span:
                                _plan, receipt, _operation_id = import_inline(
                                    media,
                                    request,
                                    f"bench-{label}-{index}",
                                    phase,
                                    validate_plan=lambda plan: _require_plan(plan, count),
                                )
                            phase["output_bytes"] = sum(path.stat().st_size for path in storage_root.rglob("*.fits"))
                            return receipt

                        def validate(receipt, *, database=database, kind=kind, runtime=runtime, storage_root=storage_root) -> None:
                            """Check the expected FITS import outcome for this iteration."""
                            assert receipt.status == "completed", str(receipt)[:800]
                            assert receipt.failed_count == 0 and receipt.remaining_count == 0
                            assert receipt.created_count == (count if kind == "image" else 1)
                            if kind == "sequence":
                                assert receipt.created[0].file_count == count
                                assert runtime.assets.get(receipt.created[0].asset_id).file_count == count
                            else:
                                assert all(item.file_count == 1 for item in receipt.created)
                            _assert_products(
                                database,
                                runtime,
                                storage_root,
                                kind=kind,
                                expected=expected,
                                width=width,
                                height=height,
                            )
                            current = {path.name: (path.stat().st_size, path.stat().st_mtime_ns) for path in paths}
                            assert current == source_stats, "Source files changed during import"

                        trial.measure(
                            operation,
                            validate=validate,
                            check=f"{label}: {count} outputs match source pixels, type, order and registration",
                            metrics=phase,
                        )
                    finally:
                        database.close_benchmark_database()


SCENARIOS = (
    Scenario(
        id="storage.fits_import",
        layer="storage",
        business="media_import",
        title="FITS import: V01-V12",
        description="Independent image versus sequence, serial/parallel conversion, checkpoint windows and detailed SQL/file/wait profiling.",
        owner="tests/performance/storage",
        entry="tests/performance/storage/fits_import.py",
        runner=run,
        scales={
            "smoke": {
                "count": 3,
                "width": 512,
                "height": 384,
                "workers": 4,
                "checkpoint": 64,
                "checkpoints": [1, 3],
            },
            "standard": {
                "count": 100,
                "width": 512,
                "height": 384,
                "workers": 4,
                "checkpoint": 64,
                "checkpoints": [1, 8, 16, 32, 64, 128],
            },
            "large": {
                "count": 1000,
                "width": 6000,
                "height": 4000,
                "workers": 4,
                "checkpoint": 64,
                "checkpoints": [64],
            },
            "stress": {
                "count": 1000,
                "width": 6000,
                "height": 4000,
                "workers": 4,
                "checkpoint": 64,
                "checkpoints": [64],
            },
        },
        tags=("v01-v12", "fits", "import", "sql", "files", "threads"),
    ),
)
