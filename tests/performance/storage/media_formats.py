"""Production media format coverage across image, RAW, SER and video imports."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

import av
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
from astrophoto.services.media.decoding.ser import HEADER as SER_HEADER

_REQUIRED_STAGE_NODES = frozenset(
    {
        "scenario.total",
        "workflow.import.preview",
        "workflow.import.commit",
        "workflow.import.execute",
        "workflow.import.conversion_window",
        "workflow.import.publish_image_batch",
        "workflow.import.stage_members",
        "workflow.import.prepare_file",
        "media.convert",
        "media.convert_to_fits",
        "media.read_pixels",
        "file.write_stage",
        "file.os.fsync",
        "db.transaction.write",
        "db.commit",
        "workflow.import.receipt",
    }
)
_FORMAT_STAGE_NODES = {
    "fits-uint16": frozenset({"media.astropy_hdu_data", "media.fits_encode", "media.fits_read_raw"}),
    "fits-int16": frozenset({"media.astropy_hdu_data", "media.fits_encode", "media.fits_read_raw"}),
    "fits-float32": frozenset({"media.astropy_hdu_data", "media.fits_create_hdu", "media.fits_write_hdu", "media.fits_read_raw"}),
    "fits-extra-hdu": frozenset({"media.astropy_hdu_data", "media.fits_encode", "media.fits_read_raw"}),
    "tiff-uint16": frozenset({"media.tifffile_asarray", "media.fits_encode", "media.fits_read_raw"}),
    "tiff-rgb8": frozenset({"media.tifffile_asarray", "media.fits_encode", "media.fits_read_raw"}),
    "png-uint16": frozenset({"media.pillow_open", "media.pillow_tobytes", "media.fits_encode", "media.fits_read_raw"}),
    "png-uint8": frozenset({"media.pillow_open", "media.pillow_tobytes", "media.fits_encode", "media.fits_read_raw"}),
    "jpeg-rgb8": frozenset({"media.pillow_open", "media.pillow_tobytes", "media.fits_encode", "media.fits_read_raw"}),
    "dng-uint16": frozenset({"media.rawpy_open", "media.raw_image_visible", "media.fits_encode", "media.fits_read_raw"}),
}


@dataclass(frozen=True, slots=True)
class FormatSample:
    label: str
    media_type: str
    path: Path
    expected: np.ndarray | None
    product: str


def _write_samples(root: Path, width: int, height: int, frames: int, seed: int) -> tuple[list[FormatSample], list[FormatSample]]:
    rng = np.random.default_rng(seed)
    mono = rng.integers(0, 60_000, (height, width), dtype=np.uint16)
    mono8 = rng.integers(0, 256, (height, width), dtype=np.uint8)
    mono_i16 = rng.integers(-30_000, 30_000, (height, width), dtype=np.int16)
    mono_f32 = (rng.random((height, width), dtype=np.float32) * 2000.0 - 1000.0).astype(np.float32)
    rgb = rng.integers(0, 256, (height, width, 3), dtype=np.uint8)
    samples: list[FormatSample] = []
    rejected: list[FormatSample] = []

    def add(label: str, media_type: str, path: Path, expected: np.ndarray | None, product: str) -> None:
        samples.append(FormatSample(label, media_type, path, expected, product))

    path = root / "mono.fits"
    fits.writeto(path, mono, header=fits.Header({"OBJECT": "remove"}))
    add("fits-uint16", "image", path, mono, "fits")

    path = root / "mono-int16.fits"
    fits.writeto(path, mono_i16, header=fits.Header({"OBJECT": "remove"}))
    add("fits-int16", "image", path, mono_i16, "fits")

    path = root / "mono-float32.fits"
    fits.writeto(path, mono_f32, header=fits.Header({"OBJECT": "remove"}))
    add("fits-float32", "image", path, mono_f32, "fits")

    path = root / "mono-extra-hdu.fits"
    fits.HDUList([fits.PrimaryHDU(mono), fits.ImageHDU(mono[:16, :16])]).writeto(path)
    add("fits-extra-hdu", "image", path, mono, "fits")

    path = root / "mono.tiff"
    tifffile.imwrite(path, mono)
    add("tiff-uint16", "image", path, mono, "fits")

    path = root / "color.tiff"
    tifffile.imwrite(path, rgb)
    add("tiff-rgb8", "image", path, np.moveaxis(rgb, -1, 0), "fits")

    path = root / "mono16.png"
    Image.fromarray(mono).save(path)
    add("png-uint16", "image", path, mono, "fits")

    path = root / "mono8.png"
    Image.fromarray(mono8, mode="L").save(path)
    add("png-uint8", "image", path, mono8, "fits")

    path = root / "color.jpg"
    Image.fromarray(rgb, mode="RGB").save(path, quality=95)
    with Image.open(path) as image:
        decoded = np.moveaxis(np.asarray(image.convert("RGB")), -1, 0)
    add("jpeg-rgb8", "image", path, decoded, "fits")

    path = root / "mosaic.dng"
    tifffile.imwrite(
        path,
        mono,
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
    with rawpy.imread(str(path)) as raw:
        assert np.array_equal(raw.raw_image_visible, mono)
    add("dng-uint16", "image", path, mono, "fits")

    ser_w, ser_h = width // 4, height // 4
    path = root / "mono.ser"
    with path.open("xb") as stream:
        stream.write(SER_HEADER.pack(b"LUCAM-RECORDER", 0, 0, 0, ser_w, ser_h, 16, frames, b"", 0, 0))
        for index in range(frames):
            frame = mono[:ser_h, :ser_w].copy()
            frame[0, 0] = index
            stream.write(frame.tobytes())
    add("ser-uint16", "video", path, None, "ser")

    path = root / "mono-timestamps.ser"
    timestamps = np.array([10_000_000 + index * 10_000_000 for index in range(frames)], dtype="<u8")
    with path.open("xb") as stream:
        stream.write(
            SER_HEADER.pack(
                b"LUCAM-RECORDER",
                0,
                0,
                0,
                ser_w,
                ser_h,
                16,
                frames,
                b"",
                0,
                int(timestamps[0]),
            )
        )
        for index in range(frames):
            frame = mono[:ser_h, :ser_w].copy()
            frame[0, 0] = index
            stream.write(frame.tobytes())
        stream.write(timestamps.tobytes())
    add("ser-timestamped", "video", path, None, "ser")

    path = root / "rgb.mp4"
    with av.open(str(path), "w") as container:
        track = container.add_stream("libx264rgb", rate=24)
        track.width = ser_w
        track.height = ser_h
        track.pix_fmt = "rgb24"
        track.options = {"crf": "0", "preset": "ultrafast"}
        for index in range(frames):
            frame_pixels = rgb[:ser_h, :ser_w].copy()
            frame_pixels[0, 0, 0] = index % 256
            for packet in track.encode(av.VideoFrame.from_ndarray(frame_pixels, format="rgb24")):
                container.mux(packet)
        for packet in track.encode():
            container.mux(packet)
    add("mp4-rgb8", "video", path, None, "ser")

    valid = root / "mono.fits"
    truncated_fits = root / "truncated.fits"
    raw = valid.read_bytes()
    truncated_fits.write_bytes(raw[: len(raw) // 2])
    rejected.append(FormatSample("reject-truncated-fits", "image", truncated_fits, None, "blocked"))

    truncated_ser = root / "truncated.ser"
    ser_bytes = (root / "mono.ser").read_bytes()
    truncated_ser.write_bytes(ser_bytes[:-2])
    rejected.append(FormatSample("reject-truncated-ser", "video", truncated_ser, None, "blocked"))
    return samples, rejected


def _product_file(media: IsolatedMedia) -> tuple[str, Path, int]:
    with media.database.open_read_session() as session:
        asset_name, media_type, stored_filename, size_bytes = session.execute(
            select(
                MediaAssetRecord.media_asset_name,
                MediaAssetRecord.asset_media_type,
                ManagedFileRecord.managed_file_stored_filename,
                ManagedFileRecord.managed_file_size_bytes,
            ).join(ManagedFileRecord, ManagedFileRecord.media_asset_id == MediaAssetRecord.media_asset_id)
        ).one()
        relative = media.runtime.files.asset_relative_key(media_type, asset_name, stored_filename)
        return asset_name, media.runtime.files.managed_path(relative), int(size_bytes)


def _verify_fits(media: IsolatedMedia, expected: np.ndarray) -> None:
    _name, path, size_bytes = _product_file(media)
    with fits.open(path, memmap=False) as hdus:
        assert len(hdus) == 1, len(hdus)
        assert "OBJECT" not in hdus[0].header
        result = hdus[0].data
        assert result.dtype.name == expected.dtype.name, (result.dtype, expected.dtype)
        assert result.shape == expected.shape, (result.shape, expected.shape)
        assert np.array_equal(result, expected)
    assert size_bytes == path.stat().st_size


def _verify_video(media: IsolatedMedia, sample: FormatSample) -> None:
    _name, path, size_bytes = _product_file(media)
    assert path.suffix == ".ser"
    if sample.label.startswith("ser-"):
        assert path.read_bytes() == sample.path.read_bytes()
    else:
        with sample.path.open("rb") as source, path.open("rb") as output:
            header = SER_HEADER.unpack(output.read(SER_HEADER.size))
            container = av.open(source)
            try:
                video = container.streams.video[0]
                expected_count = int(header[7])
                assert header[0] == b"LUCAM-RECORDER" and header[2] in (100, 101)
                assert header[6] == 8
                count = 0
                for frame in container.decode(video):
                    pixels = np.ascontiguousarray(frame.to_ndarray(format="rgb24"))
                    assert output.read(pixels.nbytes) == pixels.tobytes(), count
                    count += 1
                assert count == expected_count
                assert not output.read(1)
            finally:
                container.close()
    assert size_bytes == path.stat().st_size


def _require_allowed(plan) -> None:
    if not plan.allowed or plan.total != 1:
        raise AssertionError(plan.blockers)


def _execute_import(context: ScenarioContext, sample: FormatSample, artifact_root: Path) -> None:
    for index in range(context.warmup + context.runs):
        warmup = index < context.warmup
        with tempfile.TemporaryDirectory(prefix="format-bench-", dir=artifact_root) as temporary:
            media = create_media(Path(temporary))
            trial = context.trial(
                sample.label,
                index,
                warmup=warmup,
                load={
                    "media_type": sample.media_type,
                    "input_bytes": sample.path.stat().st_size,
                    "product": sample.product,
                },
                database=media.database,
            )
            phases: dict[str, float | int] = {"input_bytes": sample.path.stat().st_size}
            try:
                request = MediaImportInput(
                    media_type=sample.media_type,
                    source=HostPathsSource(kind="host_paths", paths=[str(sample.path)]),
                )

                def operation(*, index=index, media=media, phases=phases, request=request, trial=trial):
                    """Run the import for this input format."""
                    profiler = trial.profiler
                    scope = profiler.span("scenario.total", category="scenario") if profiler is not None else nullcontext()
                    with scope:
                        _plan, receipt, _operation_id = import_inline(
                            media,
                            request,
                            f"format-{sample.label}-{index}",
                            phases,
                            validate_plan=_require_allowed,
                        )
                    _name, product, _size_bytes = _product_file(media)
                    phases["output_bytes"] = product.stat().st_size
                    return receipt

                def validate(receipt, *, media=media) -> None:
                    """Check the published result for the selected media format."""
                    assert receipt.status == "completed" and receipt.created_count == 1
                    assert receipt.failed_count == 0 and receipt.remaining_count == 0
                    if sample.product == "fits":
                        assert sample.expected is not None
                        _verify_fits(media, sample.expected)
                    else:
                        _verify_video(media, sample)

                trial.measure(
                    operation,
                    validate=validate,
                    check=f"{sample.label}: decoded product matches source content",
                    metrics=phases,
                )
            finally:
                media.close()


def _execute_rejection(context: ScenarioContext, sample: FormatSample, artifact_root: Path) -> None:
    for index in range(context.warmup + context.runs):
        warmup = index < context.warmup
        with tempfile.TemporaryDirectory(prefix="reject-bench-", dir=artifact_root) as temporary:
            media = create_media(Path(temporary))
            trial = context.trial(
                sample.label,
                index,
                warmup=warmup,
                load={"media_type": sample.media_type, "input_bytes": sample.path.stat().st_size, "expected": "blocked"},
                database=media.database,
            )
            phases: dict[str, float] = {}
            try:
                request = MediaImportInput(
                    media_type=sample.media_type,
                    source=HostPathsSource(kind="host_paths", paths=[str(sample.path)]),
                )

                def operation(*, media=media, phases=phases, request=request):
                    """Submit an unsupported input and capture its failure."""
                    from astrophoto.services.media.imports.preview import preview

                    started = time.perf_counter()
                    plan = preview(media.runtime, request)
                    phases["preview_ms"] = (time.perf_counter() - started) * 1000
                    phases["blocked"] = 1
                    return plan

                def validate(plan) -> None:
                    assert not plan.allowed and plan.blockers, plan
                    assert plan.state == "blocked"

                trial.measure(
                    operation,
                    validate=validate,
                    check=f"{sample.label}: malformed payload is rejected during preview",
                    metrics=phases,
                )
            finally:
                media.close()


def run(context: ScenarioContext) -> None:
    params = context.scale_parameters
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="format-dataset-", dir=artifact_root) as temporary:
        samples, rejected = _write_samples(
            Path(temporary),
            int(params["width"]),
            int(params["height"]),
            int(params["frames"]),
            context.seed,
        )
        valid = samples
        if context.mode == "trace":
            valid = [sample for sample in samples if sample.label == "mp4-rgb8"]
            rejected = []
        for sample in valid:
            _execute_import(context, sample, artifact_root)
        if context.mode != "trace":
            for sample in rejected:
                _execute_rejection(context, sample, artifact_root)


def _require_stage_profile(context: ScenarioContext, sample: FormatSample) -> None:
    if context.mode != "profile":
        return
    row = context.rows[-1]
    if row.get("warmup"):
        return
    profile = row.get("profile")
    assert isinstance(profile, dict), f"{sample.label}: missing Profile output"
    functions = profile.get("functions")
    assert isinstance(functions, dict), f"{sample.label}: missing function timings"
    required = _REQUIRED_STAGE_NODES.union(_FORMAT_STAGE_NODES[sample.label])
    missing = sorted(required.difference(functions))
    assert not missing, f"{sample.label}: missing stage nodes {missing}"


def run_image_stages(context: ScenarioContext) -> None:
    params = context.scale_parameters
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="image-stage-dataset-", dir=artifact_root) as temporary:
        samples, _rejected = _write_samples(
            Path(temporary),
            int(params["width"]),
            int(params["height"]),
            int(params["frames"]),
            context.seed,
        )
        for sample in (item for item in samples if item.media_type == "image"):
            _execute_import(context, sample, artifact_root)
            _require_stage_profile(context, sample)


SCENARIOS = (
    Scenario(
        id="storage.media_formats",
        layer="storage",
        business="media_decoding",
        title="Media format decoding and conversion coverage",
        description="FITS, TIFF, PNG, JPEG, DNG, SER and MP4 with precision, RGB, extra-HDU, timestamp and truncation cases.",
        owner="tests/performance/storage",
        entry="tests/performance/storage/media_formats.py",
        runner=run,
        scales={
            "smoke": {"width": 256, "height": 256, "frames": 3},
            "standard": {"width": 1024, "height": 768, "frames": 24},
            "large": {"width": 3072, "height": 2048, "frames": 64},
        },
        tags=("media", "fits", "raw", "tiff", "png", "jpeg", "ser", "video"),
    ),
    Scenario(
        id="storage.image_import_stages",
        layer="storage",
        business="media_import",
        title="Image import stage timings by format",
        description="Per-format production import with node-level Profile timings for FITS, TIFF, PNG, JPEG and DNG images.",
        owner="tests/performance/storage",
        entry="tests/performance/storage/media_formats.py",
        runner=run_image_stages,
        scales={
            "smoke": {"width": 256, "height": 256, "frames": 1},
            "standard": {"width": 1024, "height": 768, "frames": 1},
            "detail": {"width": 3072, "height": 2048, "frames": 1},
        },
        default_scale="standard",
        modes=("benchmark", "profile"),
        tags=("media", "fits", "raw", "tiff", "png", "jpeg", "stages", "profile"),
    ),
)
