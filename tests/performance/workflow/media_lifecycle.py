"""Production media workflow benchmarks for queueing, append, cancel and retry paths."""

from __future__ import annotations

import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from threading import Event
from unittest.mock import patch

import numpy as np
from astropy.io import fits
from sqlalchemy import func, select
from tests.performance.support.async_bridge import AsyncBridge
from tests.performance.support.media import IsolatedMedia, create_media, import_inline
from tests.performance.support.runtime import InlineRunner, application
from tests.performance.support.scenario import Scenario, ScenarioContext

from astrophoto.core.config import RuntimeAppSettings, RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.repositories.assets.sources import append_asset_sources as real_append_sources
from astrophoto.schemas.assets import AssetQuery, DeleteInput
from astrophoto.schemas.media import (
    AppendTarget,
    ExportDestinationInput,
    ExportInput,
    HostPathsSource,
    LibraryImagesSource,
    MediaImportInput,
    RetryImportInput,
)
from astrophoto.services.assets import AssetLibraryService, AssetTokenManager
from astrophoto.services.media import MediaLibraryService
from astrophoto.services.media.deletion import delete_managed_asset, read_asset_deletion_impact
from astrophoto.services.media.exports.export import create_export_destination, schedule_asset_export
from astrophoto.services.media.imports import publish as import_publish_module
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.operations import cancel_media_operation
from astrophoto.services.media.receipts import read_export_receipt, read_import_receipt, read_operation_detail
from astrophoto.services.media.recovery.startup import recover_startup_operations
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.media import ManagedMediaPaths, publication


def _scope(trial):
    return trial.profiler.span("scenario.total", category="scenario") if trial.profiler is not None else nullcontext()


def _dataset(root: Path, count: int, width: int, height: int, seed: int) -> tuple[list[Path], dict[str, int]]:
    source = root / "sources"
    source.mkdir(parents=True)
    rng = np.random.default_rng(seed)
    paths: list[Path] = []
    expected: dict[str, int] = {}
    for index in range(count):
        value = int(rng.integers(0, 60_000))
        path = source / f"frame_{index:05d}.fits"
        fits.writeto(path, np.full((height, width), value, dtype=np.uint16), overwrite=True)
        paths.append(path)
        expected[path.name] = value
    return paths[:count], expected


def _assert_products(
    media: IsolatedMedia | None,
    *,
    database: DatabaseTransactionManager | None = None,
    storage_root: Path | None = None,
    count: int,
    width: int,
    height: int,
    pixels: dict[str, int] | None = None,
) -> None:
    db = database or media.database
    root = storage_root or media.storage_root
    products = sorted(root.rglob("*.fits"))
    assert len(products) == count, (len(products), count)
    with db.open_read_session() as session:
        assert session.scalar(select(func.count()).select_from(MediaAssetRecord)) is not None
        assert session.scalar(select(func.count()).select_from(ManagedFileRecord)) == count
    for path in products:
        with fits.open(path, memmap=False) as hdus:
            assert len(hdus) == 1
            assert hdus[0].data.shape == (height, width)
            if pixels is not None:
                assert np.all(hdus[0].data == pixels[path.stem + ".fits"])


def _poll_receipt(runtime, operation_id: int, limit: int, profiler, phases: dict[str, int | float]):
    started = time.perf_counter()
    polls = 0
    scope = profiler.span("workflow.queue_wait", category="wait") if profiler is not None else nullcontext()
    with scope:
        while True:
            receipt = read_import_receipt(runtime, operation_id, maximum_item_count=limit)
            polls += 1
            if receipt.status not in ("queued", "running"):
                break
            if time.perf_counter() - started > 60:
                raise TimeoutError("operation did not finish")
            time.sleep(0.001)
    phases["queue_wait_ms"] = (time.perf_counter() - started) * 1000
    phases["poll_count"] = polls
    return receipt


def _run_formal(
    context: ScenarioContext,
    *,
    run_root: Path,
    paths: list[Path],
    width: int,
    height: int,
    workers: int,
    checkpoint: int,
    label: str,
    trial_index: int,
    warmup: bool,
    cancel_after_submit: bool,
) -> None:
    settings = RuntimeAppSettings(
        data_home=run_root,
        media=RuntimeMediaSettings(conversion_workers=workers, import_checkpoint_files=checkpoint),
    )
    bridge = AsyncBridge()
    manager = application(run_root, settings=settings)
    app = bridge.run(manager.__aenter__())
    try:
        with app.storage.acquire_library_service_binding() as binding:
            media = binding.active_library_services.library_media_runtime
            trial = context.trial(
                label,
                trial_index,
                warmup=warmup,
                load={"count": len(paths), "workers": workers, "checkpoint": checkpoint, "queue": "formal"},
                database=media.database,
            )
            phases: dict[str, int | float] = {}
            request = MediaImportInput(
                media_type="sequence",
                source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths]),
            )

            def operation():
                with _scope(trial):
                    started = time.perf_counter()
                    plan = build_import_preview(media, request)
                    preview_end = time.perf_counter()
                    phases["preview_ms"] = (preview_end - started) * 1000
                    assert plan.allowed, plan.blockers
                    accepted = commit_import_plan(media, plan.preview_id, f"formal-{label}-{trial_index}")
                    submit_end = time.perf_counter()
                    phases["submit_ms"] = (submit_end - preview_end) * 1000
                    cancelled = None
                    if cancel_after_submit:
                        cancel_started = time.perf_counter()
                        cancelled = cancel_media_operation(
                            media, accepted.operation_id, operation_caller_scope="workbench", media_operation_kind="import"
                        )
                        phases["cancel_response_ms"] = (time.perf_counter() - cancel_started) * 1000
                        phases["cancel_requested"] = int(cancelled.cancel_requested)
                    receipt = _poll_receipt(media, accepted.operation_id, len(paths) + 1, trial.profiler, phases)
                    phases["receipt_ms"] = (time.perf_counter() - submit_end) * 1000
                    return receipt, cancelled

            def validate(outcome) -> None:
                receipt, cancelled = outcome
                if cancel_after_submit:
                    assert receipt.status in ("completed", "cancelled", "partial"), receipt
                    assert receipt.failed_count == 0, receipt
                    assert cancelled is not None
                    if cancelled.cancel_requested:
                        assert receipt.status != "failed"
                else:
                    assert receipt.status == "completed" and receipt.failed_count == 0
                    assert receipt.created_count == 1 and receipt.created[0].file_count == len(paths)
                product_count = len(list(media.managed_media_paths.library_storage_root.rglob("*.fits")))
                if receipt.status == "completed":
                    assert product_count == len(paths)
                else:
                    assert product_count == 0

            trial.measure(
                operation,
                validate=validate,
                check=f"{label}: formal queue reaches a consistent terminal receipt",
                metrics=phases,
            )
    finally:
        bridge.run(manager.__aexit__(None, None, None))
        bridge.close()


def _run_inline_variant(
    context: ScenarioContext,
    *,
    root: Path,
    paths: list[Path],
    expected: dict[str, int],
    label: str,
    trial_index: int,
    warmup: bool,
    width: int,
    height: int,
    workers: int,
    checkpoint: int,
    append_count: int,
) -> None:
    """Measure the selected media lifecycle in one isolated library."""
    media = create_media(root, workers=workers, checkpoint=checkpoint)
    try:
        trial = context.trial(
            label,
            trial_index,
            warmup=warmup,
            load={
                "count": len(paths),
                "append_count": append_count if label.startswith("append-") else 0,
                "workers": workers,
                "checkpoint": checkpoint,
                "queue": "inline",
            },
            database=media.database,
        )
        phases: dict[str, int | float] = {}
        try:
            if label == "inline-sequence":
                request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths]),
                )

                def operation():
                    with _scope(trial):
                        _plan, receipt, _operation_id = import_inline(
                            media,
                            request,
                            f"inline-{trial_index}",
                            phases,
                            validate_plan=lambda plan: _require_allowed(plan),
                        )
                    return receipt

                def validate(receipt) -> None:
                    assert receipt.status == "completed" and receipt.created_count == 1
                    assert receipt.created[0].file_count == len(paths)
                    _assert_products(media, count=len(paths), width=width, height=height, pixels=expected)

                trial.measure(operation, validate=validate, check="inline sequence import is complete", metrics=phases)
            elif label in {"append-one", "append-batch"}:
                initial_count = len(paths) - append_count
                initial_request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths[:initial_count]]),
                )
                _plan, initial_receipt, _operation_id = import_inline(
                    media,
                    initial_request,
                    f"append-setup-{trial_index}",
                )
                asset_id = initial_receipt.created[0].asset_id
                version = media.runtime.asset_record_service.read_asset_detail(asset_id).row_version
                append_paths = paths[initial_count:]
                request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in append_paths]),
                    append_to=AppendTarget(asset_id=asset_id, expected_version=version),
                )

                def operation():
                    with _scope(trial):
                        _plan, receipt, _operation_id = import_inline(
                            media,
                            request,
                            f"append-{trial_index}",
                            phases,
                            validate_plan=lambda plan: _require_allowed(plan),
                        )
                    return receipt

                def validate(receipt) -> None:
                    assert receipt.status == "completed"
                    assert receipt.added_count == len(append_paths)
                    assert receipt.file_count == len(paths)
                    assert media.runtime.asset_record_service.read_asset_detail(asset_id).file_count == len(paths)
                    _assert_products(media, count=len(paths), width=width, height=height, pixels=expected)

                trial.measure(operation, validate=validate, check="append preserves all frames", metrics=phases)
            elif label == "library-copy":
                copy_count = min(4, len(paths))
                source_request = MediaImportInput(
                    media_type="image",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths[:copy_count]]),
                )
                _plan, source_receipt, _operation_id = import_inline(
                    media,
                    source_request,
                    f"copy-setup-{trial_index}",
                )
                source_items = [
                    {
                        "asset_id": item.asset_id,
                        "expected_version": media.runtime.asset_record_service.read_asset_detail(item.asset_id).row_version,
                    }
                    for item in source_receipt.created
                ]
                request = MediaImportInput(
                    media_type="sequence",
                    source=LibraryImagesSource(kind="images", items=source_items),
                    name=f"Copied {trial_index}",
                )

                def operation():
                    with _scope(trial):
                        _plan, receipt, _operation_id = import_inline(
                            media,
                            request,
                            f"copy-{trial_index}",
                            phases,
                            validate_plan=lambda plan: _require_allowed(plan),
                        )
                    return receipt

                def validate(receipt) -> None:
                    assert receipt.status == "completed" and receipt.created_count == 1
                    assert receipt.created[0].file_count == copy_count
                    assert len(list(media.storage_root.rglob("*.fits"))) == (copy_count * 2)

                trial.measure(operation, validate=validate, check="library copy creates a sequence from images", metrics=phases)
            elif label == "rollback-library-copy":
                copy_count = min(3, len(paths))
                source_request = MediaImportInput(
                    media_type="image",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths[:copy_count]]),
                )
                _plan, source_receipt, _operation_id = import_inline(
                    media,
                    source_request,
                    f"rollback-setup-{trial_index}",
                )
                source_items = [
                    {
                        "asset_id": item.asset_id,
                        "expected_version": media.runtime.asset_record_service.read_asset_detail(item.asset_id).row_version,
                    }
                    for item in source_receipt.created
                ]
                request = MediaImportInput(
                    media_type="sequence",
                    source=LibraryImagesSource(kind="images", items=source_items),
                    name=f"Rollback {trial_index}",
                )
                plan = build_import_preview(media.runtime, request)
                assert plan.allowed, plan.blockers
                accepted = commit_import_plan(media.runtime, plan.preview_id, f"rollback-{trial_index}")

                def fail_registration(session, result_id, inputs):
                    real_append_sources(session, result_id, inputs)
                    raise RuntimeError("benchmark rollback after optimistic child writes")

                def operation():
                    with _scope(trial):
                        with patch.object(import_publish_module, "append_asset_sources", fail_registration):
                            media.runner.jobs[accepted.operation_id](MediaOperationControlState(Event(), Event()))
                        receipt = read_import_receipt(media.runtime, accepted.operation_id, maximum_item_count=copy_count + 1)
                        return receipt

                def validate(receipt) -> None:
                    assert receipt.status == "failed", receipt
                    assert receipt.created_count == 0 and receipt.failed_count == 1
                    assert len(list(media.storage_root.rglob("*.fits"))) == copy_count
                    assert media.runtime.asset_record_service.list_asset_summaries(AssetQuery(limit=50)).total == copy_count

                trial.measure(
                    operation,
                    validate=validate,
                    check="library-copy rollback leaves no sequence rows or published files",
                    metrics=phases,
                )
            elif label == "same-key-resend":
                request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths]),
                )
                plan = build_import_preview(media.runtime, request)
                assert plan.allowed, plan.blockers
                submit_calls = [0]
                original_submit = media.runner.submit_media_operation

                def counted_submit(*args, **kwargs):
                    submit_calls[0] += 1
                    return original_submit(*args, **kwargs)

                media.runner.submit_media_operation = counted_submit

                def operation():
                    with _scope(trial):
                        started = time.perf_counter()
                        first = commit_import_plan(media.runtime, plan.preview_id, "resend-key")
                        first_end = time.perf_counter()
                        second = commit_import_plan(media.runtime, plan.preview_id, "resend-key")
                        second_end = time.perf_counter()
                        phases["first_commit_ms"] = (first_end - started) * 1000
                        phases["duplicate_commit_ms"] = (second_end - first_end) * 1000
                        assert first.operation_id == second.operation_id
                        assert submit_calls[0] == 1
                        media.runner.jobs[first.operation_id](MediaOperationControlState(Event(), Event()))
                        receipt = read_import_receipt(media.runtime, first.operation_id, maximum_item_count=len(paths) + 1)
                        return receipt

                def validate(receipt) -> None:
                    assert receipt.status == "completed" and receipt.created_count == 1
                    assert submit_calls[0] == 1
                    _assert_products(media, count=len(paths), width=width, height=height, pixels=expected)

                trial.measure(operation, validate=validate, check="same key schedules exactly one operation", metrics=phases)
            elif label == "retry-partial":
                repair_count = min(3, len(paths))
                original_paths = paths[:repair_count]
                original_bytes = [path.read_bytes() for path in original_paths]
                request = MediaImportInput(
                    media_type="image",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in original_paths]),
                )

                def operation():
                    with _scope(trial):
                        started = time.perf_counter()
                        plan = build_import_preview(media.runtime, request)
                        assert plan.allowed, plan.blockers
                        accepted = commit_import_plan(media.runtime, plan.preview_id, "partial-key")
                        original_paths[1].write_bytes(original_bytes[1][:-2048])
                        media.runner.jobs[accepted.operation_id](MediaOperationControlState(Event(), Event()))
                        partial = read_import_receipt(media.runtime, accepted.operation_id, maximum_item_count=repair_count + 1)
                        assert partial.status == "partial" and partial.failed_count == 1, partial
                        assert partial.retryable_units == [1]
                        original_created = {item.asset_id for item in partial.created}
                        original_paths[1].write_bytes(original_bytes[1])
                        retry_plan = build_import_preview(
                            media.runtime,
                            MediaImportInput(
                                media_type="image",
                                source=HostPathsSource(kind="host_paths", paths=[str(original_paths[1])]),
                                retry_for={"operation_id": accepted.operation_id, "unit_index": 1},
                            ),
                        )
                        assert retry_plan.allowed, retry_plan.blockers
                        retried = retry_import_operation(
                            media.runtime,
                            accepted.operation_id,
                            RetryImportInput(
                                unit_indices=[1],
                                idempotency_key="retry-key",
                                preview_id=retry_plan.preview_id,
                            ),
                            operation_caller_scope="workbench",
                        )
                        media.runner.jobs[retried.operation_id](MediaOperationControlState(Event(), Event()))
                        final = read_import_receipt(media.runtime, accepted.operation_id, maximum_item_count=repair_count + 1)
                        phases["retry_total_ms"] = (time.perf_counter() - started) * 1000
                        return partial, final, original_created

                def validate(outcome) -> None:
                    partial, final, original_created = outcome
                    assert partial.status == "partial" and partial.failed_count == 1
                    assert final.status == "completed" and final.failed_count == 0
                    assert final.created_count == repair_count
                    assert original_created.issubset({item.asset_id for item in final.created})
                    _assert_products(media, count=repair_count, width=width, height=height, pixels=expected)

                trial.measure(operation, validate=validate, check="retry completes failed unit without redoing successes", metrics=phases)
            elif label == "reopen-receipt":
                request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths]),
                )
                _plan, receipt, operation_id = import_inline(media, request, f"reopen-{trial_index}")
                assert receipt.status == "completed"
                media.database.close_database_server()
                reopened: DatabaseTransactionManager | None = None

                def operation():
                    """Run the measured media operation inside its assigned phase."""
                    nonlocal reopened
                    with _scope(trial):
                        reopened = media.database.open_database_cluster()
                        if trial.profiler is not None:
                            trial.profiler.attach_engine(reopened._database_read_engine)
                            trial.profiler.attach_engine(reopened._database_write_engine)
                        files = ManagedMediaPaths(LibraryStorageLayout(media.storage_root))
                        runtime = MediaLibraryService(
                            database_transaction_manager=reopened,
                            asset_record_service=AssetLibraryService(reopened, AssetTokenManager("bench", "bench"), files),
                            managed_media_paths=files,
                            media_operation_runner=InlineRunner(reopened, RuntimeMediaSettings()),
                            media_runtime_settings=RuntimeMediaSettings(),
                            application_runtime_id="bench",
                        )
                        return read_import_receipt(runtime, operation_id, maximum_item_count=len(paths) + 1)

                def validate(reopened_receipt) -> None:
                    assert reopened_receipt.status == "completed"
                    assert reopened_receipt.created_count == 1
                    assert reopened_receipt.created[0].asset_id == receipt.created[0].asset_id

                try:
                    trial.measure(
                        operation,
                        validate=validate,
                        check="reopened database returns the same completed receipt",
                        metrics=phases,
                    )
                finally:
                    if reopened is not None:
                        reopened.close_database_engines()
            elif label == "recovery-unconfirmed":
                initial_path = paths[0]
                extra_path = paths[1]
                initial_request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(initial_path)]),
                )
                _plan, initial_receipt, _operation_id = import_inline(
                    media,
                    initial_request,
                    f"recovery-setup-{trial_index}",
                )
                asset_id = initial_receipt.created[0].asset_id
                version = media.runtime.asset_record_service.read_asset_detail(asset_id).row_version
                append_request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(extra_path)]),
                    append_to=AppendTarget(asset_id=asset_id, expected_version=version),
                )
                plan = build_import_preview(media.runtime, append_request)
                assert plan.allowed, plan.blockers
                accepted = commit_import_plan(media.runtime, plan.preview_id, f"recovery-{trial_index}")
                original_publish = publication.publish_staged_file

                def interrupted(*args, **kwargs):
                    original_publish(*args, **kwargs)
                    raise AstroPhotoError(ApplicationErrorCode.WRITE_UNCONFIRMED)

                def operation():
                    """Run the measured media operation inside its assigned phase."""
                    with _scope(trial):
                        with patch.object(publication, "publish_staged_file", interrupted):
                            media.runner.jobs[accepted.operation_id](MediaOperationControlState(Event(), Event()))
                        unconfirmed = read_import_receipt(media.runtime, accepted.operation_id)
                        assert unconfirmed.status == "unconfirmed", unconfirmed
                        media.database.close_database_server()
                        reopened = media.database.open_database_cluster()
                        try:
                            files = ManagedMediaPaths(LibraryStorageLayout(media.storage_root))
                            runtime = MediaLibraryService(
                                database_transaction_manager=reopened,
                                asset_record_service=AssetLibraryService(reopened, AssetTokenManager("bench", "bench"), files),
                                managed_media_paths=files,
                                media_operation_runner=InlineRunner(
                                    reopened,
                                    RuntimeMediaSettings(conversion_workers=workers, import_checkpoint_files=checkpoint),
                                ),
                                media_runtime_settings=RuntimeMediaSettings(conversion_workers=workers, import_checkpoint_files=checkpoint),
                                application_runtime_id="bench",
                            )
                            recover_startup_operations(runtime)
                            detail = read_operation_detail(runtime, accepted.operation_id)
                            phases["recovered"] = 1
                            return detail, runtime.asset_record_service.read_asset_detail(asset_id), files
                        finally:
                            reopened.close_database_engines()

                def validate(outcome) -> None:
                    detail, asset, files = outcome
                    assert not detail.cleanup_pending
                    assert asset.file_count == 1
                    assert len(list(files.library_storage_root.rglob("*.fits"))) == 1

                trial.measure(
                    operation,
                    validate=validate,
                    check="unconfirmed publication is recovered without replacing registered content",
                    metrics=phases,
                )
            elif label == "export-cleanup":
                request = MediaImportInput(
                    media_type="sequence",
                    source=HostPathsSource(kind="host_paths", paths=[str(path) for path in paths[: min(3, len(paths))]]),
                )
                _plan, imported, _operation_id = import_inline(
                    media,
                    request,
                    f"export-setup-{trial_index}",
                )
                asset_id = imported.created[0].asset_id
                version = media.runtime.asset_record_service.read_asset_detail(asset_id).row_version
                export_dir = root / "export-target"
                export_dir.mkdir()

                def operation():
                    with _scope(trial):
                        started = time.perf_counter()
                        destination = create_export_destination(
                            media.runtime,
                            ExportDestinationInput(directory=str(export_dir)),
                        )
                        accepted = schedule_asset_export(
                            media.runtime,
                            asset_id,
                            ExportInput(
                                expected_version=version,
                                destination=destination.destination,
                                idempotency_key=f"export-{trial_index}",
                            ),
                        )
                        media.runner.jobs[accepted.operation_id](MediaOperationControlState(Event(), Event()))
                        exported = read_export_receipt(media.runtime, accepted.operation_id)
                        phases["export_ms"] = (time.perf_counter() - started) * 1000
                        assert exported.status == "completed", exported
                        assert exported.copied_count == min(3, len(paths))
                        impact = read_asset_deletion_impact(media.runtime, asset_id)
                        assert impact.allowed, impact
                        cleanup_started = time.perf_counter()
                        deleted = delete_managed_asset(
                            media.runtime,
                            asset_id,
                            DeleteInput(
                                expected_version=impact.row_version,
                                confirmation=impact.confirmation,
                                idempotency_key=f"delete-{trial_index}",
                            ),
                        )
                        media.runner.jobs[deleted.operation_id](MediaOperationControlState(Event(), Event()))
                        detail = read_operation_detail(media.runtime, deleted.operation_id)
                        phases["cleanup_ms"] = (time.perf_counter() - cleanup_started) * 1000
                        phases["exported_files"] = len(list(export_dir.rglob("*.fits")))
                        return detail, exported

                def validate(outcome) -> None:
                    detail, exported = outcome
                    assert detail.status == "completed" and not detail.cleanup_pending
                    assert detail.result and detail.result.get("deleted") is True
                    assert exported.copied_count == min(3, len(paths))
                    assert not list(media.storage_root.rglob("*.fits"))

                trial.measure(
                    operation,
                    validate=validate,
                    check="export copies every frame and cleanup removes the managed asset",
                    metrics=phases,
                )
            else:
                raise AssertionError(label)
        finally:
            if media.database is not None:
                try:
                    media.database.close_benchmark_database()
                except Exception:
                    pass
    finally:
        pass


def _require_allowed(plan) -> None:
    if not plan.allowed:
        raise AssertionError(plan.blockers)


def run(context: ScenarioContext) -> None:
    params = context.scale_parameters
    count = int(params["count"])
    width = int(params["width"])
    height = int(params["height"])
    workers = int(params["workers"])
    checkpoint = int(params["checkpoint"])
    append_count = int(params["append"])
    artifact_root = (Path(__file__).resolve().parents[3] / ".artifact").resolve()
    artifact_root.mkdir(parents=True, exist_ok=True)
    variants = (
        "inline-sequence",
        "formal-queue-sequence",
        "append-one",
        "append-batch",
        "library-copy",
        "rollback-library-copy",
        "same-key-resend",
        "cancel-import",
        "retry-partial",
        "reopen-receipt",
        "recovery-unconfirmed",
        "export-cleanup",
    )
    if context.mode == "trace":
        variants = ("formal-queue-sequence",)
    with tempfile.TemporaryDirectory(prefix="workflow-dataset-", dir=artifact_root) as dataset_temp:
        paths, expected = _dataset(Path(dataset_temp), count, width, height, context.seed)
        for label in variants:
            for index in range(context.warmup + context.runs):
                warmup = index < context.warmup
                with tempfile.TemporaryDirectory(prefix="workflow-run-", dir=artifact_root) as run_temp:
                    root = Path(run_temp)
                    if label in {"formal-queue-sequence", "cancel-import"}:
                        _run_formal(
                            context,
                            run_root=root / "data",
                            paths=paths,
                            width=width,
                            height=height,
                            workers=workers,
                            checkpoint=checkpoint,
                            label=label,
                            trial_index=index,
                            warmup=warmup,
                            cancel_after_submit=label == "cancel-import",
                        )
                    else:
                        _run_inline_variant(
                            context,
                            root=root,
                            paths=paths,
                            expected=expected,
                            label=label,
                            trial_index=index,
                            warmup=warmup,
                            width=width,
                            height=height,
                            workers=workers,
                            checkpoint=checkpoint,
                            append_count=append_count,
                        )


SCENARIOS = (
    Scenario(
        id="workflow.media_lifecycle",
        layer="workflow",
        business="media_operations",
        title="Media workflow lifecycle and concurrency",
        description="Inline versus formal queue, append windows, library copy, idempotent resend, cancel, partial retry and reopen receipts.",
        owner="tests/performance/workflow",
        entry="tests/performance/workflow/media_lifecycle.py",
        runner=run,
        scales={
            "smoke": {
                "count": 8,
                "append": 2,
                "width": 512,
                "height": 384,
                "workers": 4,
                "checkpoint": 64,
            },
            "standard": {
                "count": 32,
                "append": 8,
                "width": 512,
                "height": 384,
                "workers": 4,
                "checkpoint": 64,
            },
            "large": {
                "count": 100,
                "append": 20,
                "width": 1024,
                "height": 768,
                "workers": 4,
                "checkpoint": 64,
            },
        },
        tags=("v01", "v06", "v07", "v08", "v11", "queue", "cancel", "retry", "append"),
    ),
)
