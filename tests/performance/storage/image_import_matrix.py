"""Large and small 16-bit image import matrix across representative formats."""

from __future__ import annotations

import shutil
import tempfile
from contextlib import nullcontext
from pathlib import Path

import numpy as np
import rawpy
import tifffile
from astropy.io import fits
from PIL import Image
from sqlalchemy import select
from tests.performance.support.media import IsolatedMedia, create_media, import_inline
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput

_FORMATS = ("fits-uint16", "dng-uint16", "tiff-uint16", "png-uint16")
_EXTENSIONS = {
    "fits-uint16": ".fits",
    "dng-uint16": ".dng",
    "tiff-uint16": ".tiff",
    "png-uint16": ".png",
}
_REQUIRED_STAGE_NODES = frozenset(
    {
        "scenario.total",
        "workflow.import.preview",
        "workflow.import.commit",
        "workflow.import.execute",
        "workflow.import.conversion_window",
        "workflow.import.stage_members",
        "workflow.import.prepare_file",
        "media.convert",
        "media.convert_to_fits",
        "media.read_pixels",
        "media.ascontiguousarray",
        "media.fits_create_hdu",
        "media.fits_read_raw",
        "file.source_fingerprint",
        "file.write_stage",
        "file.stream_write",
        "file.os.fsync",
        "file.create_asset_stage",
        "file.publish_asset_stage",
        "file.rename_directory_verified",
        "file.verify_manifest",
        "db.transaction.read",
        "db.transaction.write",
        "db.session_commit",
        "db.identity_verify",
        "db.sql",
        "db.orm_flush",
        "db.connection.connect",
        "workflow.import.receipt",
    }
)
_FORMAT_STAGE_NODES = {
    "fits-uint16": frozenset({"media.astropy_hdu_data", "media.fits_encode"}),
    "dng-uint16": frozenset({"media.rawpy_open", "media.raw_image_visible", "media.fits_encode"}),
    "tiff-uint16": frozenset({"media.tifffile_asarray", "media.fits_encode"}),
    "png-uint16": frozenset({"media.pillow_open", "media.pillow_tobytes", "media.fits_encode"}),
}


def _fits_size(width: int, height: int) -> int:
    pixels = width * height * 2
    return 2880 * (1 + (pixels + 2879) // 2880)


def _expected_pixels(base: np.ndarray, index: int) -> np.ndarray:
    pixels = base.copy()
    pixels.flat[0] = index % 60_000
    pixels.flat[1] = (index * 7919) % 60_000
    return pixels


def _write_dng(path: Path, pixels: np.ndarray) -> None:
    tifffile.imwrite(
        path,
        pixels,
        photometric=32803,
        metadata=None,
        extratags=[
            (50706, "B", 4, (1, 4, 0, 0), False),
            (50707, "B", 4, (1, 1, 0, 0), False),
            (50708, "s", 0, "Benchmark camera", False),
            (33421, "H", 2, (2, 2), False),
            (33422, "B", 4, (0, 1, 1, 2), False),
            (50717, "I", 1, 16383, False),
            (50721, "2i", 9, tuple(x for value in (1, 0, 0, 0, 1, 0, 0, 0, 1) for x in (value, 1)), False),
            (50778, "H", 1, 21, False),
        ],
    )


def _write_dataset(
    root: Path,
    file_format: str,
    count: int,
    width: int,
    height: int,
    seed: int,
    *,
    clean_fits: bool,
) -> tuple[list[Path], np.ndarray, int, dict[str, tuple[int, int]]]:
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 60_000, (height, width), dtype=np.uint16)
    extension = _EXTENSIONS[file_format]
    paths: list[Path] = []
    for index in range(count):
        path = root / f"frame_{index:05d}{extension}"
        pixels = _expected_pixels(base, index)
        if file_format == "fits-uint16":
            fits.writeto(path, pixels, header=None if clean_fits else fits.Header({"OBJECT": "remove"}), overwrite=False)
        elif file_format == "dng-uint16":
            _write_dng(path, pixels)
            if index == 0:
                with rawpy.imread(str(path)) as raw:
                    assert np.array_equal(raw.raw_image_visible, pixels)
        elif file_format == "tiff-uint16":
            tifffile.imwrite(path, pixels)
        else:
            Image.fromarray(pixels).save(path)
        paths.append(path)
    paths.sort(key=lambda item: item.name)
    stats = {path.name: (path.stat().st_size, path.stat().st_mtime_ns) for path in paths}
    return paths, base, sum(size for size, _mtime in stats.values()), stats


def _require_plan(plan, count: int) -> None:
    assert plan.allowed and plan.total == count, (plan.blockers, plan.total, count)


def _product_rows(media: IsolatedMedia) -> list[tuple[object, ...]]:
    with media.database.open_read_session() as session:
        return [
            (
                asset.media_asset_id,
                asset.asset_media_type,
                asset.media_asset_name,
                managed.managed_file_position,
                managed.managed_file_original_filename,
                managed.managed_file_stored_filename,
                managed.managed_file_format,
                managed.managed_file_size_bytes,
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
        ]


def _verify_products(
    media: IsolatedMedia,
    *,
    media_type: str,
    paths: list[Path],
    base: np.ndarray,
    width: int,
    height: int,
    full_pixels: bool,
) -> None:
    count = len(paths)
    products = list(media.storage_root.rglob("*.fits"))
    assert len(products) == count, (len(products), count)
    rows = _product_rows(media)
    assert len(rows) == count, (len(rows), count)
    assets = {row[0] for row in rows}
    aggregate = len(assets) == 1 if media_type == "sequence" else len(assets) == count
    assert aggregate, (media_type, len(assets), count)
    names = [path.name for path in paths]
    name_to_index = {name: index for index, name in enumerate(names)}
    assert {row[4] for row in rows} == set(names)
    if media_type == "sequence":
        ordered = [row[4] for row in sorted(rows, key=lambda item: item[3])]
        assert ordered == names
    else:
        assert all(row[3] == 0 for row in rows)
    expected_size = _fits_size(width, height)
    for (
        _asset_id,
        asset_media_type,
        asset_name,
        _position,
        original_filename,
        stored_filename,
        file_format,
        size_bytes,
        file_width,
        file_height,
        channels,
        bit_depth,
        sample_type,
    ) in rows:
        assert file_format == "fits"
        assert file_width == width and file_height == height
        assert channels == 1 and bit_depth == 16 and sample_type == "uint16"
        assert size_bytes == expected_size
        relative = media.runtime.files.asset_relative_key(asset_media_type, asset_name, stored_filename)
        path = media.runtime.files.managed_path(relative)
        assert path.stat().st_size == expected_size
        if not full_pixels:
            continue
        expected = _expected_pixels(base, name_to_index[original_filename])
        with fits.open(path, memmap=False) as hdus:
            assert len(hdus) == 1 and "OBJECT" not in hdus[0].header
            assert hdus[0].data.dtype == np.uint16
            assert hdus[0].data.shape == (height, width)
            assert np.array_equal(hdus[0].data, expected)


def _require_stage_profile(context: ScenarioContext, label: str, file_format: str) -> None:
    if context.mode != "profile":
        return
    row = context.rows[-1]
    if row.get("warmup"):
        return
    profile = row.get("profile")
    assert isinstance(profile, dict), f"{label}: missing Profile output"
    assert not profile.get("truncated"), f"{label}: Profile exceeded max events"
    functions = profile.get("functions")
    assert isinstance(functions, dict), f"{label}: missing function timings"
    workflow_node = "workflow.import.publish_unit" if label.endswith("-sequence") else "workflow.import.publish_image_batch"
    required = _REQUIRED_STAGE_NODES.union(_FORMAT_STAGE_NODES[file_format], {workflow_node})
    if context.scale_parameters.get("clean_fits"):
        conversion = {name for name in required if name.startswith("media.")}
        assert not conversion.intersection(functions), f"{label}: clean FITS was re-encoded"
        required = required.difference(conversion).union({"file.stage_copy"})
    missing = sorted(required.difference(functions))
    assert not missing, f"{label}: missing stage nodes {missing}"


def _run_trial(
    context: ScenarioContext,
    artifact_root: Path,
    *,
    label: str,
    media_type: str,
    file_format: str,
    paths: list[Path],
    base: np.ndarray,
    input_bytes: int,
    source_stats: dict[str, tuple[int, int]],
    width: int,
    height: int,
    workers: int,
    checkpoint: int,
    trial_index: int,
    warmup: bool,
) -> None:
    count = len(paths)
    with tempfile.TemporaryDirectory(prefix="image-matrix-run-", dir=artifact_root) as temporary:
        media = create_media(Path(temporary), workers=workers, checkpoint=checkpoint)
        try:
            trial = context.trial(
                label,
                trial_index,
                warmup=warmup,
                load={
                    "format": file_format,
                    "media_type": media_type,
                    "count": count,
                    "width": width,
                    "height": height,
                    "workers": workers,
                    "checkpoint": checkpoint,
                    "input_bytes": input_bytes,
                },
                database=media.database,
            )
            phases = {"input_bytes": input_bytes, "output_bytes": _fits_size(width, height) * count}
            request = MediaImportInput(
                media_type=media_type,
                source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths]),
            )

            def operation():
                profiler = trial.profiler
                scope = profiler.span("scenario.total", category="scenario") if profiler is not None else nullcontext()
                with scope:
                    return import_inline(
                        media,
                        request,
                        f"matrix-{label}-{trial_index}",
                        phases,
                        validate_plan=lambda plan: _require_plan(plan, count),
                    )

            def validate(result) -> None:
                _plan, receipt, _operation_id = result
                assert receipt.status == "completed", str(receipt)[:800]
                assert receipt.failed_count == 0 and receipt.remaining_count == 0
                if media_type == "sequence":
                    assert receipt.created_count == 1
                    assert receipt.created[0].file_count == count
                else:
                    assert receipt.created_count == count
                    assert all(item.file_count == 1 for item in receipt.created)
                _verify_products(
                    media,
                    media_type=media_type,
                    paths=paths,
                    base=base,
                    width=width,
                    height=height,
                    full_pixels=not warmup,
                )
                current = {path.name: (path.stat().st_size, path.stat().st_mtime_ns) for path in paths}
                assert current == source_stats, "Source files changed during import"

            trial.measure(
                operation,
                validate=validate,
                check=f"{label}: {count} outputs match pixels, type, order and registration",
                metrics=phases,
            )
            _require_stage_profile(context, label, file_format)
        finally:
            media.close()


def run(context: ScenarioContext) -> None:
    params = context.scale_parameters
    count = int(params["count"])
    width = int(params["width"])
    height = int(params["height"])
    workers = int(params["workers"])
    checkpoint = int(params["checkpoint"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    required = 2 * _fits_size(width, height) * count + 2 * 1024**3
    available = shutil.disk_usage(artifact_root).free
    if available < required:
        raise RuntimeError(f"image import matrix requires {required} free bytes, found {available}")
    clean_fits = bool(params.get("clean_fits", False))
    for file_format in ("fits-uint16",) if clean_fits else _FORMATS:
        with tempfile.TemporaryDirectory(prefix=f"image-matrix-{file_format}-", dir=artifact_root) as temporary:
            paths, base, input_bytes, source_stats = _write_dataset(
                Path(temporary),
                file_format,
                count,
                width,
                height,
                context.seed,
                clean_fits=clean_fits,
            )
            for media_type in ("image", "sequence"):
                label = f"{file_format}-{media_type}"
                for trial_index in range(context.warmup + context.runs):
                    _run_trial(
                        context,
                        artifact_root,
                        label=label,
                        media_type=media_type,
                        file_format=file_format,
                        paths=paths,
                        base=base,
                        input_bytes=input_bytes,
                        source_stats=source_stats,
                        width=width,
                        height=height,
                        workers=workers,
                        checkpoint=checkpoint,
                        trial_index=trial_index,
                        warmup=trial_index < context.warmup,
                    )


SCENARIOS = (
    Scenario(
        id="storage.image_import_matrix",
        layer="storage",
        business="media_import",
        title="Four-format image import matrix",
        description="FITS, DNG, TIFF and PNG uint16 imports for large and small batches as independent Images and Sequences.",
        owner="tests/performance/storage",
        entry="tests/performance/storage/image_import_matrix.py",
        runner=run,
        scales={
            "smoke": {"count": 2, "width": 128, "height": 128, "workers": 4, "checkpoint": 64},
            "large-3": {"count": 3, "width": 6000, "height": 4000, "workers": 4, "checkpoint": 64},
            "small-100": {"count": 100, "width": 512, "height": 512, "workers": 4, "checkpoint": 64},
            "small-100-fits": {"count": 100, "width": 512, "height": 512, "workers": 4, "checkpoint": 64, "clean_fits": 1},
            "large-30": {"count": 30, "width": 6000, "height": 4000, "workers": 4, "checkpoint": 64},
            "small-1000": {"count": 1000, "width": 512, "height": 512, "workers": 4, "checkpoint": 64},
        },
        default_scale="smoke",
        modes=("benchmark", "profile"),
        tags=("media", "fits", "dng", "tiff", "png", "import", "matrix", "stages", "profile"),
    ),
)
