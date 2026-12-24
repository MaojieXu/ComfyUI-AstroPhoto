"""Asset preview cache, concurrency and handle-release benchmarks."""

from __future__ import annotations

import asyncio
import os
import tempfile
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.io import fits
from sqlalchemy import select
from tests.performance.support.async_bridge import AsyncBridge
from tests.performance.support.media import create_media, import_inline
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.assets.preview import AssetPreviewService
from astrophoto.services.media.pixels import PixelFrameBuffer


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _write_sources(root: Path, count: int, width: int, height: int, seed: int) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    paths = []
    for index in range(count):
        path = root / f"preview_{index:02d}.fits"
        pixels = rng.integers(0, 20_000, (height, width), dtype=np.uint16)
        fits.writeto(path, pixels, overwrite=True)
        paths.append(path)
    return paths


def _prepared_assets(root: Path, sources: list[Path]):
    media = create_media(root)
    request = MediaImportInput(
        media_type="image",
        source=HostPathsSource(kind="host_paths", paths=[str(path) for path in sources]),
    )
    _plan, receipt, _operation_id = import_inline(media, request, f"preview-setup-{root.name}")
    assert receipt.status == "completed"
    assets = []
    with media.database.open_read_session() as session:
        for created in receipt.created:
            detail = media.runtime.asset_record_service.read_asset_detail(created.asset_id)
            file_id = session.scalar(
                select(ManagedFileRecord.managed_file_id)
                .where(ManagedFileRecord.media_asset_id == detail.id)
                .order_by(ManagedFileRecord.managed_file_position)
                .limit(1)
            )
            relative = media.runtime.managed_media_paths.build_asset_relative_key(
                "image",
                detail.name,
                session.scalar(
                    select(ManagedFileRecord.managed_file_stored_filename)
                    .where(ManagedFileRecord.media_asset_id == detail.id)
                    .order_by(ManagedFileRecord.managed_file_position)
                    .limit(1)
                ),
            )
            assets.append(
                {
                    "asset_id": detail.id,
                    "version": detail.row_version,
                    "file_id": int(file_id),
                    "path": media.runtime.managed_media_paths.resolve_managed_file_path(relative),
                }
            )
    return media, assets


def run(context: ScenarioContext) -> None:
    params = context.scale_parameters
    count = int(params["assets"])
    width = int(params["width"])
    height = int(params["height"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    variants = ("preview-miss", "preview-hit", "preview-rapid-switch", "preview-concurrent-wait", "preview-cancelled")
    if context.mode == "trace":
        variants = ("preview-concurrent-wait",)
    with tempfile.TemporaryDirectory(prefix="preview-dataset-", dir=artifact_root) as temporary:
        sources = _write_sources(Path(temporary), count, width, height, context.seed)
        for label in variants:
            for index in range(context.warmup + context.runs):
                warmup = index < context.warmup
                with tempfile.TemporaryDirectory(prefix="preview-run-", dir=artifact_root) as run_temp:
                    root = Path(run_temp)
                    media, assets = _prepared_assets(root, sources)
                    bridge = AsyncBridge()
                    try:
                        service = AssetPreviewService(media.database, media.runtime.managed_media_paths, RuntimePreviewSettings())
                        trial = context.trial(
                            label,
                            index,
                            warmup=warmup,
                            load={"assets": count, "width": width, "height": height},
                            database=media.database,
                        )
                        phases: dict[str, int | float] = {}
                        if label == "preview-hit":
                            bridge.run(
                                service.load_asset_preview(
                                    assets[0]["asset_id"],
                                    assets[0]["version"],
                                    assets[0]["file_id"],
                                )
                            )
                        if label == "preview-miss":
                            service = AssetPreviewService(media.database, media.runtime.managed_media_paths, RuntimePreviewSettings())

                        def record_cache(*, phases=phases, service=service) -> None:
                            """Record cache observations for the selected preview case."""
                            phases["cache_items"] = len(service._frame_cache_by_identity)
                            phases["cache_bytes"] = service._cached_payload_byte_count

                        def operation(*, assets=assets, bridge=bridge, label=label, phases=phases, service=service, trial=trial):
                            """Run the node preview operation with the current case's inputs."""
                            with _scope(trial):
                                if label in {"preview-miss", "preview-hit"}:
                                    output = bridge.run(
                                        service.load_asset_preview(
                                            assets[0]["asset_id"],
                                            assets[0]["version"],
                                            assets[0]["file_id"],
                                        )
                                    )
                                    phases["returned_bytes"] = len(output.packed_pixel_bytes)
                                    record_cache()
                                    return output
                                if label == "preview-rapid-switch":
                                    order = [0, 1, 2, 0, 1, 2][: max(6, count)]
                                    outputs = [
                                        bridge.run(
                                            service.load_asset_preview(
                                                assets[position % len(assets)]["asset_id"],
                                                assets[position % len(assets)]["version"],
                                                assets[position % len(assets)]["file_id"],
                                            )
                                        )
                                        for position in order
                                    ]
                                    phases["returned_bytes"] = sum(len(item.packed_pixel_bytes) for item in outputs)
                                    record_cache()
                                    return outputs
                                if label == "preview-cancelled":

                                    async def cancelled_preview(*, assets=assets, service=service):
                                        """Exercise cancellation within the active preview request."""
                                        try:
                                            await service.load_asset_preview(
                                                assets[0]["asset_id"],
                                                assets[0]["version"],
                                                assets[0]["file_id"],
                                                is_request_connected=lambda: False,
                                            )
                                        except asyncio.CancelledError:
                                            return "cancelled"
                                        return "completed"

                                    result = bridge.run(cancelled_preview())
                                    record_cache()
                                    return result

                                async def concurrent(*, assets=assets, service=service):
                                    """Run the preview request under concurrent load."""
                                    return await asyncio.gather(
                                        *(
                                            service.load_asset_preview(
                                                assets[0]["asset_id"],
                                                assets[0]["version"],
                                                assets[0]["file_id"],
                                            )
                                            for _ in range(8)
                                        )
                                    )

                                outputs = bridge.run(concurrent())
                                phases["returned_bytes"] = sum(len(item.packed_pixel_bytes) for item in outputs)
                                record_cache()
                                return outputs

                        def validate(outputs, *, assets=assets, label=label, service=service) -> None:
                            """Check the expected node preview outcome for this iteration."""
                            if isinstance(outputs, str):
                                assert outputs == "cancelled" and not service._frame_cache_by_identity
                            else:
                                frames = [outputs] if isinstance(outputs, PixelFrameBuffer) else outputs
                                assert frames and all(
                                    len(f.packed_pixel_bytes) == f.image_width_pixels * f.image_height_pixels * f.image_channel_count > 0
                                    for f in frames
                                )
                                if label == "preview-concurrent-wait":
                                    assert all(output == outputs[0] for output in outputs)
                            assert service._cached_payload_byte_count <= service.preview_runtime_settings.preview_cache_capacity_bytes
                            if assets:
                                path = assets[0]["path"]
                                moved = path.with_suffix(".probe")
                                os.replace(path, moved)
                                os.replace(moved, path)

                        trial.measure(
                            operation,
                            validate=validate,
                            check=f"{label}: preview bytes, cache bounds and file-handle release",
                            metrics=phases,
                        )
                    finally:
                        bridge.close()
                        media.close()


SCENARIOS = (
    Scenario(
        id="workflow.preview_service",
        layer="workflow",
        business="asset_preview",
        title="Preview miss, cache hit, rapid switching and concurrent wait",
        description="Real AssetPreviewService decoding cache, coalesced concurrent misses and verified handle release.",
        owner="tests/performance/workflow",
        entry="tests/performance/workflow/preview_service.py",
        runner=run,
        scales={
            "smoke": {"assets": 3, "width": 128, "height": 128},
            "standard": {"assets": 3, "width": 512, "height": 512},
            "large": {"assets": 3, "width": 2048, "height": 2048},
        },
        tags=("preview", "cache", "async", "v20"),
    ),
)
