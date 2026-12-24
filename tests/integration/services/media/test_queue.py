import asyncio
from contextlib import nullcontext
from threading import Event

import numpy as np
import pytest
from astropy.io import fits
from tests.support.media import create_asset_file

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.media import ExportDestinationInput, ExportInput, HostPathsSource, MediaImportInput, RepairInput
from astrophoto.services.media import MediaRuntime
from astrophoto.services.media.exports.export import export_asset, export_destination
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.operations import cancel
from astrophoto.services.media.receipts import export_receipt, import_receipt, operation_detail
from astrophoto.services.media.repair import repair_file
from astrophoto.services.media.runner import AssetOperationRunner
from astrophoto.storage.library.runtime import LibraryServiceBinding


@pytest.fixture
def media_queue(isolated_transaction_manager, asset_service, asset_files, monkeypatch):
    settings = RuntimeMediaSettings(max_workers=1, max_pending=0)
    runner = AssetOperationRunner(settings)
    monkeypatch.setattr(
        runner,
        "acquire_storage",
        lambda: nullcontext(LibraryServiceBinding(isolated_transaction_manager.library_instance_id, asset_service)),
    )
    try:
        yield MediaRuntime(
            database=isolated_transaction_manager,
            assets=asset_service,
            files=asset_files,
            runner=runner,
            settings=settings,
            runtime_id="queue-test",
        )
    finally:
        runner.stop_accepting()
        asyncio.run(runner.drain())


def export_request(service, destination, version):
    destination.mkdir()
    target = export_destination(service, ExportDestinationInput(directory=str(destination)))
    return ExportInput(expected_version=version, destination=target.destination, idempotency_key="queue-export")


@pytest.mark.parametrize("kind", ["export", "repair"])
def test_full_queue_replays_original_operation_once(isolated_transaction_manager, media_queue, tmp_path, monkeypatch, kind):
    service = media_queue
    asset_id, file_id, version = create_asset_file(isolated_transaction_manager, service.files)
    managed = service.files.resolve_asset_directory("image", "Source") / "source.fit"
    destination = tmp_path / "exported"
    if kind == "export":
        data = export_request(service, destination, version)
    else:
        backup = tmp_path / "backup.fit"
        managed.unlink()
        fits.writeto(backup, np.arange(4, dtype=np.int16).reshape(2, 2))
        data = RepairInput(
            expected_version=version,
            source=HostPathsSource(kind="host_paths", paths=[str(backup)]),
            idempotency_key="queue-repair",
        )
        check = repair_file(service, asset_id, file_id, data)
        data = data.model_copy(update={"confirmation": check.confirmation})

    def accept(request):
        if kind == "export":
            return export_asset(service, asset_id, request)
        return repair_file(service, asset_id, file_id, request)

    release = Event()
    available = Event()
    blocker = service.runner.submit(-1, lambda _: release.wait(timeout=10))
    blocker.add_done_callback(lambda _: available.set())
    try:
        blocked = accept(data)
        assert blocked.status == "blocked"
        operation = operation_detail(service, blocked.operation_id)
        assert operation.status == "blocked"
        assert operation.error.reason_code == "operation_queue_unavailable"
        assert accept(data) == blocked
        with pytest.raises(AstroPhotoError) as conflict:
            accept(data.model_copy(update={"expected_version": version + 1}))
        assert conflict.value.code == ApplicationErrorCode.REVISION_CONFLICT
    finally:
        release.set()
    assert available.wait(timeout=10)

    submit = service.runner.submit
    jobs = []

    def record_job(operation_id, work):
        job = submit(operation_id, work)
        jobs.append(job)
        return job

    monkeypatch.setattr(service.runner, "submit", record_job)
    replay = accept(data)
    assert replay.operation_id == blocked.operation_id
    assert replay.status == "queued"
    jobs[0].result(timeout=10)
    completed = accept(data)
    assert completed.operation_id == blocked.operation_id
    assert completed.status == "completed"
    assert len(jobs) == 1
    if kind == "export":
        output = destination / f"Source ({blocked.operation_id})" / "source.fit"
        assert output.read_bytes() == managed.read_bytes()
    else:
        np.testing.assert_array_equal(fits.getdata(managed), fits.getdata(backup))
        assert service.assets.get(asset_id).row_version == version + 1


@pytest.mark.parametrize("kind", ["import", "export"])
def test_cancel_after_commit_before_runner_registration(isolated_transaction_manager, media_queue, tmp_path, monkeypatch, fits_probe, kind):
    service = media_queue
    submit = service.runner.submit
    jobs = []

    def cancel_before_submit(operation_id, work):
        receipt = cancel(service, operation_id, caller_scope="workbench", kind=kind)
        assert receipt.cancel_requested
        job = submit(operation_id, work)
        jobs.append(job)
        return job

    monkeypatch.setattr(service.runner, "submit", cancel_before_submit)
    if kind == "import":
        source = tmp_path / "M31.fit"
        source.write_bytes(b"FITS-CONTENT")
        plan = preview(service, MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source)])))
        accepted = commit(service, plan.preview_id, "cancel-before-import")
    else:
        asset_id, _, version = create_asset_file(isolated_transaction_manager, service.files)
        destination = tmp_path / "exported"
        accepted = export_asset(service, asset_id, export_request(service, destination, version))
    jobs[0].result(timeout=10)
    operation = operation_detail(service, accepted.operation_id)
    assert operation.status == "cancelled"
    assert operation.cancel_requested
    if kind == "import":
        receipt = import_receipt(service, accepted.operation_id)
        assert receipt.created_count == 0
        assert receipt.remaining == [0]
    else:
        assert export_receipt(service, accepted.operation_id).copied_count == 0
        assert list(destination.iterdir()) == []
