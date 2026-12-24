"""Production media rename and missing-file replacement benchmarks."""

from __future__ import annotations

import tempfile
from contextlib import nullcontext
from pathlib import Path
from threading import Event

import numpy as np
from astropy.io import fits
from tests.performance.support.media import IsolatedMedia, create_media, import_inline
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.database.models import ManagedFileRecord
from astrophoto.schemas.assets import AssetPatch
from astrophoto.schemas.media import HostPathsSource, MediaImportInput, RepairInput
from astrophoto.services.media.receipts import read_operation_detail
from astrophoto.services.media.repair import restore_managed_media_file
from astrophoto.services.media.runner import MediaOperationControlState


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _write_fits(path: Path, value: int, width: int = 128, height: int = 128) -> None:
    fits.writeto(path, np.full((height, width), value, dtype=np.uint16), overwrite=True)


def _import_one(root: Path, source: Path, media: IsolatedMedia, key: str) -> tuple[int, int, int, str]:
    request = MediaImportInput(
        media_type="image",
        source=HostPathsSource(kind="host_paths", paths=[str(source)]),
    )
    _plan, receipt, _operation_id = import_inline(media, request, key)
    assert receipt.status == "completed" and receipt.created_count == 1
    asset = media.runtime.asset_record_service.read_asset_detail(receipt.created[0].asset_id)
    with media.database.open_read_session() as session:
        file = session.query(ManagedFileRecord).filter(ManagedFileRecord.media_asset_id == asset.id).one()
        return asset.id, asset.row_version, file.managed_file_id, file.managed_file_stored_filename


def run(context: ScenarioContext) -> None:
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    variants = ("asset-rename", "repair-missing-file")
    if context.mode == "trace":
        variants = ("repair-missing-file",)
    for label in variants:
        for index in range(context.warmup + context.runs):
            warmup = index < context.warmup
            with tempfile.TemporaryDirectory(prefix="repair-bench-", dir=artifact_root) as temporary:
                root = Path(temporary)
                source = root / "source.fits"
                _write_fits(source, 1000 + index)
                media = create_media(root / "run")
                try:
                    asset_id, version, file_id, stored_filename = _import_one(
                        root,
                        source,
                        media,
                        f"media-repair-setup-{index}",
                    )
                    trial = context.trial(
                        label,
                        index,
                        warmup=warmup,
                        load={"operation": label, "width": 128, "height": 128},
                        database=media.database,
                    )
                    phases: dict[str, int | float] = {}
                    if label == "asset-rename":
                        new_name = f"Renamed {index} {source.stem}"
                        old_directory = media.runtime.managed_media_paths.resolve_asset_directory(
                            "image", media.runtime.asset_record_service.read_asset_detail(asset_id).name
                        )
                        new_directory = media.runtime.managed_media_paths.resolve_asset_directory("image", new_name)

                        def operation(*, asset_id=asset_id, media=media, new_name=new_name, trial=trial, version=version):
                            """Run the media repair operation with the current case's inputs."""
                            with _scope(trial):
                                return media.runtime.asset_record_service.update_asset_details(
                                    asset_id,
                                    AssetPatch(expected_version=version, name=new_name),
                                ).confirmed_write_result

                        def validate(
                            result,
                            *,
                            asset_id=asset_id,
                            index=index,
                            new_directory=new_directory,
                            new_name=new_name,
                            old_directory=old_directory,
                            stored_filename=stored_filename,
                        ) -> None:
                            """Check the expected media repair outcome for this iteration."""
                            assert result.name == new_name and result.id == asset_id
                            assert new_directory.is_dir() and not old_directory.exists()
                            files = list(new_directory.iterdir())
                            assert [item.name for item in files] == [stored_filename]
                            with fits.open(files[0], memmap=False) as hdus:
                                assert np.all(hdus[0].data == 1000 + index)

                        trial.measure(
                            operation,
                            validate=validate,
                            check="asset rename moves the registered directory without changing pixels",
                            metrics=phases,
                        )
                    else:
                        managed_path = media.runtime.managed_media_paths.resolve_managed_file_path(
                            media.runtime.managed_media_paths.build_asset_relative_key(
                                "image",
                                media.runtime.asset_record_service.read_asset_detail(asset_id).name,
                                stored_filename,
                            )
                        )
                        managed_path.unlink()
                        replacement = root / "replacement.fits"
                        _write_fits(replacement, 9000 + index)

                        def operation(
                            *,
                            asset_id=asset_id,
                            file_id=file_id,
                            index=index,
                            media=media,
                            replacement=replacement,
                            trial=trial,
                            version=version,
                        ):
                            """Run the media repair operation with the current case's inputs."""
                            with _scope(trial):
                                preview_result = restore_managed_media_file(
                                    media.runtime,
                                    asset_id,
                                    file_id,
                                    RepairInput(
                                        expected_version=version,
                                        source=HostPathsSource(kind="host_paths", paths=[str(replacement)]),
                                        idempotency_key=f"repair-{index}",
                                    ),
                                    operation_caller_scope="workbench",
                                )
                                assert preview_result.confirmation
                                accepted = restore_managed_media_file(
                                    media.runtime,
                                    asset_id,
                                    file_id,
                                    RepairInput(
                                        expected_version=version,
                                        source=HostPathsSource(kind="host_paths", paths=[str(replacement)]),
                                        idempotency_key=f"repair-{index}",
                                        confirmation=preview_result.confirmation,
                                    ),
                                    operation_caller_scope="workbench",
                                )
                                media.runner.jobs[accepted.operation_id](MediaOperationControlState(Event(), Event()))
                                return read_operation_detail(media.runtime, accepted.operation_id)

                        def validate(
                            detail, *, asset_id=asset_id, index=index, managed_path=managed_path, media=media, version=version
                        ) -> None:
                            """Check the expected media repair outcome for this iteration."""
                            assert detail.status == "completed" and not detail.cleanup_pending, detail
                            assert detail.result and detail.result.get("repaired") is True, detail
                            assert media.runtime.asset_record_service.read_asset_detail(asset_id).row_version == version + 1
                            with fits.open(managed_path, memmap=False) as hdus:
                                assert np.all(hdus[0].data == 9000 + index)

                        trial.measure(
                            operation,
                            validate=validate,
                            check="missing file replacement binds the original asset and records repair",
                            metrics=phases,
                        )
                finally:
                    media.close()


SCENARIOS = (
    Scenario(
        id="workflow.media_repair",
        layer="workflow",
        business="media_management",
        title="Asset rename and missing-file repair",
        description="Production directory rename and repair preview/confirmation/worker flow with file and database verification.",
        owner="tests/performance/workflow",
        entry="tests/performance/workflow/media_repair.py",
        runner=run,
        scales={"smoke": {}, "standard": {}},
        tags=("repair", "rename", "reassociate", "v16"),
    ),
)
