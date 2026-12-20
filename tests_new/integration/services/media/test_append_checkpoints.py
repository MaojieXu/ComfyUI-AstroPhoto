from threading import Event
from unittest.mock import patch

import pytest
from tests_new.integration.services.media.helpers import create_asset_file

from astrophoto_new.core.config.media import MediaSettings
from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database.models.media_operations import AssetOperationItem
from astrophoto_new.schemas.media import AppendTarget, HostPathsSource, MediaImportInput
from astrophoto_new.services.media.imports import append
from astrophoto_new.services.media.imports.commit import commit
from astrophoto_new.services.media.imports.preview import preview
from astrophoto_new.services.media.receipts import import_receipt, operation_detail
from astrophoto_new.services.media.recovery.startup import recover_startup
from astrophoto_new.services.media.runner import OperationControl
from astrophoto_new.storage.media import publication, reading


@pytest.fixture
def queued_append(make_media, database, tmp_path, fits_probe, request):
    count, batch_size = getattr(request, "param", (5, 2))
    service, runner = make_media(MediaSettings(import_checkpoint_files=batch_size))
    asset_id, _, version = create_asset_file(database, service.files, media_type="sequence")
    sources = [tmp_path / f"extra{i}.fit" for i in range(count)]
    for source in sources:
        source.write_bytes(b"FITS-CONTENT")
    plan = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(path) for path in sources]),
            append_to=AppendTarget(asset_id=asset_id, expected_version=version),
            order="explicit",
        ),
    )
    op = commit(service, plan.preview_id, "checkpoint-append").operation_id
    return service, runner.jobs[op], op, asset_id, version


@pytest.mark.parametrize(("queued_append", "count", "batches"), [((5, 2), 5, 3), ((64, 64), 64, 1)], indirect=["queued_append"])
def test_append_writes_three_checkpoints_per_batch_and_registers_once(queued_append, database, count, batches):
    service, job, op, asset_id, version = queued_append
    with (
        patch.object(database, "write", wraps=database.write) as writes,
        patch.object(reading, "list_asset_entries", wraps=reading.list_asset_entries) as scans,
    ):
        job(OperationControl(Event(), Event()))
    receipt = import_receipt(service, op)
    assert receipt.added_count == count
    assert receipt.file_count == count + 1
    assert service.assets.get(asset_id).row_version == version + 1
    assert writes.call_count == 3 * batches + 2  # Atomic registration and task completion.
    assert scans.call_count == 2


def test_registration_failure_after_flush_rolls_back_all_batches(queued_append):
    service, job, op, asset_id, version = queued_append
    with patch.object(append, "append_sources", side_effect=ValueError("registration failed")) as register:
        job(OperationControl(Event(), Event()))
    register.assert_called_once()
    assert import_receipt(service, op).status == "failed"
    assert not operation_detail(service, op).cleanup_pending
    detail = service.assets.get(asset_id)
    assert detail.file_count == 1 and detail.row_version == version
    assert {path.name for path in service.files.asset_directory("sequence", "Source").iterdir()} == {"source.fit"}


@pytest.mark.parametrize("failure", ["ordinary", "interruption", "replacement"])
def test_failure_after_rename_before_publication_checkpoint(queued_append, database, failure):
    service, job, op, asset_id, version = queued_append
    directory = service.files.asset_directory("sequence", "Source")
    publish = publication.publish

    def interrupt(*args, **kwargs):
        published = publish(*args, **kwargs)
        if published.stored_filename == "extra2.fit":
            if failure == "ordinary":
                raise OSError("lost publication return")
            raise AstroPhotoError(ErrorCode.WRITE_UNCONFIRMED)
        return published

    with patch.object(publication, "publish", interrupt):
        job(OperationControl(Event(), Event()))
    expected = {"source.fit"}
    if failure != "ordinary":
        with database.read() as session:
            item = session.get(AssetOperationItem, (op, 2))
            assert item.stage == "staged"
            assert item.result["relative_key"] == service.files.asset_relative_key("sequence", "Source", "extra2.fit")
            assert item.result["fingerprint"] == reading.inspect(service.files, item.result["relative_key"]).as_json()
        if failure == "replacement":
            replacement = directory / "extra0.fit"
            replacement.write_bytes(b"replacement")
            expected.add(replacement.name)
        recover_startup(service)
        assert operation_detail(service, op).cleanup_pending == (failure == "replacement")
        if failure == "replacement":
            assert replacement.read_bytes() == b"replacement"
    else:
        assert import_receipt(service, op).status == "failed"
    assert {path.name for path in directory.iterdir()} == expected
    detail = service.assets.get(asset_id)
    assert detail.file_count == 1 and detail.row_version == version


def test_recovery_preserves_stage_without_checkpointed_identity(queued_append):
    service, job, op, _, _ = queued_append
    prepare = append.prepare_file
    staged = []

    def interrupt(*args):
        staged.append(prepare(*args)[0])
        raise AstroPhotoError(ErrorCode.WRITE_UNCONFIRMED)

    with patch.object(append, "prepare_file", interrupt):
        job(OperationControl(Event(), Event()))
    recover_startup(service)
    assert operation_detail(service, op).cleanup_pending
    assert service.files.staging_path(staged[0].relative_key).read_bytes() == b"FITS-CONTENT"
