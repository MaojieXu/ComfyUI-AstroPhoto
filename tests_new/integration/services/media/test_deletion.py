from shutil import copy2
from threading import Event

import pytest
from sqlalchemy import select
from tests_new.integration.services.media.helpers import create_asset_file, create_two_frame_sequence

from astrophoto_new.database.models.assets import Asset, ManagedFile
from astrophoto_new.schemas.assets import DeleteInput
from astrophoto_new.services.media.deletion import delete, deletion_impact
from astrophoto_new.services.media.frame_deletion import delete_frame, frame_deletion_impact
from astrophoto_new.services.media.receipts import operation_detail
from astrophoto_new.services.media.runner import OperationControl, OperationQueueFull
from astrophoto_new.storage.media import reading as media_reading


def test_asset_delete_stages_managed_files_then_removes_database_asset(make_media, database):
    service, runner = make_media()
    asset_id, _file_id, version = create_asset_file(database, service.files)
    impact = deletion_impact(service, asset_id)
    request = DeleteInput(
        expected_version=version,
        confirmation=impact.confirmation,
        idempotency_key="delete-asset",
    )
    accepted = delete(
        service,
        asset_id,
        request,
    )

    assert not accepted.deleted
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    receipt = delete(service, asset_id, request)
    assert receipt.deleted, operation_detail(service, accepted.operation_id).error
    assert receipt.managed_file_count == 1
    with database.read() as session:
        assert session.get(Asset, asset_id) is None
    assert media_reading.inspect_asset_entries(service.files, "image", "Source") is None


def test_asset_delete_preserves_original_file_returned_after_acceptance(make_media, database, tmp_path):
    service, runner = make_media()
    asset_id, file_id, version = create_asset_file(database, service.files)
    target = service.files.asset_directory("image", "Source") / "source.fit"
    original = target.rename(tmp_path / "moved.fit")
    impact = deletion_impact(service, asset_id)
    assert impact.allowed and impact.missing_file_ids == [file_id]
    request = DeleteInput(expected_version=version, confirmation=impact.confirmation, idempotency_key="delete-missing")
    accepted = delete(service, asset_id, request)

    original.rename(target)
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    detail = operation_detail(service, accepted.operation_id)
    assert detail.status == "failed"
    assert detail.error.reason_code == "delete_plan_changed"
    assert not delete(service, asset_id, request).deleted
    assert target.read_bytes() == b"FITS-CONTENT"
    with database.read() as session:
        assert session.get(Asset, asset_id).row_version == version
        assert session.get(ManagedFile, file_id).asset_id == asset_id


@pytest.mark.parametrize("frame", [False, True])
def test_delete_preserves_identical_replacement_after_acceptance(make_media, database, tmp_path, frame):
    service, runner = make_media()
    asset_id, file_id, _, version, second_path = create_two_frame_sequence(database, service)
    impact = frame_deletion_impact(service, asset_id, file_id) if frame else deletion_impact(service, asset_id)
    request = DeleteInput(expected_version=version, confirmation=impact.confirmation, idempotency_key="delete-replaced")
    accepted = delete_frame(service, asset_id, file_id, request) if frame else delete(service, asset_id, request)
    target = second_path.with_name("source.fit")
    original = target.rename(tmp_path / "original.fit")
    copy2(original, target)
    replacement = media_reading.source_fingerprint(target)
    assert replacement.inode != original.stat().st_ino
    assert replacement.modified_ns == original.stat().st_mtime_ns

    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    detail = operation_detail(service, accepted.operation_id)
    assert detail.status == "failed"
    assert detail.error.reason_code == ("frame_delete_snapshot_changed" if frame else "asset_delete_blocked")
    assert media_reading.source_fingerprint(target) == replacement
    with database.read() as session:
        assert session.get(ManagedFile, file_id).asset_id == asset_id


def test_sequence_frame_delete_preserves_survivor_position(make_media, database):
    service, runner = make_media()
    asset_id, first_file_id, second_file_id, version, second_path = create_two_frame_sequence(database, service)
    impact = frame_deletion_impact(service, asset_id, first_file_id)
    request = DeleteInput(
        expected_version=impact.row_version,
        confirmation=impact.confirmation,
        idempotency_key="delete-frame",
    )
    accepted = delete_frame(service, asset_id, first_file_id, request)
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    with database.read() as session:
        remaining = list(session.scalars(select(ManagedFile).where(ManagedFile.asset_id == asset_id).order_by(ManagedFile.position)))
        remaining_data = [(row.id, row.position) for row in remaining]
        asset = session.get(Asset, asset_id)
        row_version = asset.row_version
    assert remaining_data == [(second_file_id, 1)]
    assert row_version == version + 1
    assert second_path.is_file()
    detail = operation_detail(service, accepted.operation_id)
    assert detail.status == "completed" and not detail.cleanup_pending
    receipt = delete_frame(service, asset_id, first_file_id, request)
    assert receipt.operation_id == accepted.operation_id and not receipt.cleanup_pending
    assert receipt.file_count == 1 and receipt.row_version == row_version
    impact = deletion_impact(service, asset_id)
    assert impact.allowed and impact.managed_file_count == 1


def test_queue_full_keeps_delete_receipt_replayable(make_media, database, monkeypatch):
    service, runner = make_media()
    asset_id, _, version = create_asset_file(database, service.files)
    impact = deletion_impact(service, asset_id)
    request = DeleteInput(expected_version=version, confirmation=impact.confirmation, idempotency_key="queue-full")
    submit = runner.submit

    def full(*args):
        raise OperationQueueFull()

    monkeypatch.setattr(runner, "submit", full)
    original = delete(service, asset_id, request)
    assert operation_detail(service, original.operation_id).status == "blocked"
    monkeypatch.setattr(runner, "submit", submit)
    replay = delete(service, asset_id, request)
    assert replay.operation_id == original.operation_id
    runner.jobs[replay.operation_id](OperationControl(Event(), Event()))
    assert delete(service, asset_id, request).deleted
