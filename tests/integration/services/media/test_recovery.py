from threading import Event
from unittest.mock import patch

import numpy as np
import pytest
from astropy.io import fits
from sqlalchemy import select
from tests.support.media import create_asset_file, create_two_frame_sequence, mark_unconfirmed

from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.schemas.assets import DeleteInput
from astrophoto.schemas.media import AppendTarget, HostPathsSource, MediaImportInput, RepairInput
from astrophoto.services.media.deletion import delete, deletion_impact
from astrophoto.services.media.frame_deletion import delete_frame, frame_deletion_impact
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.operations import _update_item
from astrophoto.services.media.receipts import operation_detail
from astrophoto.services.media.recovery.startup import recover_startup
from astrophoto.services.media.repair import repair_file
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import deletions as media_deletions
from astrophoto.storage.media import publication as media_publication
from astrophoto.storage.media import reading as media_reading
from astrophoto.storage.media import staging as media_staging


@pytest.mark.parametrize(("unconfirmed", "conflict"), [(False, False), (True, False), (True, True)])
def test_startup_recovery_restores_an_uncommitted_asset_delete_stage(make_media, isolated_transaction_manager, unconfirmed, conflict):
    service, _runner = make_media()
    asset_id, _file_id, version = create_asset_file(isolated_transaction_manager, service.files)
    impact = deletion_impact(service, asset_id)
    request = DeleteInput(
        expected_version=version,
        confirmation=impact.confirmation,
        idempotency_key="interrupted-delete",
    )
    accepted = delete(service, asset_id, request)
    stage_key = service.files.allocate_removal_stage_key(accepted.operation_id)
    _update_item(service, accepted.operation_id, 0, stage="staging", intent={"stage_key": stage_key})
    entries = dict(media_reading.list_asset_entries(service.files, "image", "Source"))
    media_deletions.stage_asset_removal(service.files, "image", "Source", accepted.operation_id, entries, requested_stage_key=stage_key)
    if unconfirmed:
        _update_item(service, accepted.operation_id, 0, stage="staged")
        mark_unconfirmed(service, accepted.operation_id)

    if conflict:
        directory = service.files.resolve_asset_directory("image", "Source")
        directory.mkdir()
        replacement = directory / "source.fit"
        replacement.write_bytes(b"other content")
        recover_startup(service)
        blocked = operation_detail(service, accepted.operation_id)
        assert blocked.status == "blocked" and blocked.cleanup_pending
        assert media_deletions.has_asset_directory_stage(service.files, stage_key)
        assert replacement.read_bytes() == b"other content"
        replacement.unlink()
        directory.rmdir()

    recover_startup(service)

    assert not media_deletions.has_asset_directory_stage(service.files, stage_key)
    assert media_reading.inspect_asset_entries(service.files, "image", "Source") == sorted(entries.items())
    assert operation_detail(service, accepted.operation_id).status == "blocked"
    assert not operation_detail(service, accepted.operation_id).cleanup_pending
    assert deletion_impact(service, asset_id).allowed


@pytest.mark.parametrize("conflict", [False, True])
def test_startup_recovery_restores_unconfirmed_frame_delete_without_cleanup_flag(make_media, isolated_transaction_manager, conflict):
    service, _runner = make_media()
    asset_id, file_id, _, version, second_path = create_two_frame_sequence(isolated_transaction_manager, service)
    impact = frame_deletion_impact(service, asset_id, file_id)
    request = DeleteInput(expected_version=version, confirmation=impact.confirmation, idempotency_key="interrupted-frame-delete")
    accepted = delete_frame(service, asset_id, file_id, request)
    relative_key = service.files.build_asset_relative_key("sequence", "Source", "source.fit")
    identity = media_reading.read_managed_file_identity(service.files, relative_key)
    stage_key = service.files.allocate_operation_stage_key(accepted.operation_id, 0)
    _update_item(service, accepted.operation_id, 0, stage="staging", intent={"stage_key": stage_key})
    media_deletions.stage_file_deletion(service.files, relative_key, accepted.operation_id, identity, requested_stage_key=stage_key)
    _update_item(service, accepted.operation_id, 0, stage="staged")
    mark_unconfirmed(service, accepted.operation_id)

    if conflict:
        replacement = service.files.resolve_managed_file_path(relative_key)
        replacement.write_bytes(b"other frame")
        recover_startup(service)
        blocked = operation_detail(service, accepted.operation_id)
        assert blocked.status == "blocked" and blocked.cleanup_pending
        assert media_deletions.has_staged_file(service.files, stage_key)
        assert replacement.read_bytes() == b"other frame"
        replacement.unlink()

    recover_startup(service)

    detail = operation_detail(service, accepted.operation_id)
    assert detail.status == "blocked" and not detail.cleanup_pending
    assert media_reading.read_managed_file_identity(service.files, relative_key) == identity
    assert not media_deletions.has_staged_file(service.files, stage_key)
    assert second_path.read_bytes() == b"SECOND-FRAME"
    assert frame_deletion_impact(service, asset_id, file_id).allowed
    with isolated_transaction_manager.open_read_session() as session:
        assert session.get(MediaAssetRecord, asset_id).asset_row_version == version
        assert session.get(ManagedFileRecord, file_id).managed_file_position == 0


def test_startup_recovery_finishes_asset_delete_cleanup_after_database_commit(make_media, isolated_transaction_manager, monkeypatch):
    service, runner = make_media()
    asset_id, _file_id, version = create_asset_file(isolated_transaction_manager, service.files)
    impact = deletion_impact(service, asset_id)
    request = DeleteInput(
        expected_version=version,
        confirmation=impact.confirmation,
        idempotency_key="cleanup-delete",
    )
    accepted = delete(service, asset_id, request)
    purge = media_deletions.remove_staged_asset
    attempts = 0

    def fail_once(files, removal):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("temporary cleanup failure")
        return purge(files, removal)

    monkeypatch.setattr(media_deletions, "remove_staged_asset", fail_once)
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    assert delete(service, asset_id, request).cleanup_pending

    recover_startup(service)

    receipt = delete(service, asset_id, request)
    assert receipt.deleted
    assert not receipt.cleanup_pending
    assert attempts == 1


@pytest.mark.parametrize("unconfirmed", [False, True])
def test_startup_recovery_commits_a_published_repair_by_its_persisted_identity(
    make_media, isolated_transaction_manager, tmp_path, unconfirmed
):
    service, runner = make_media()
    asset_id, file_id, version = create_asset_file(isolated_transaction_manager, service.files)
    target = service.files.resolve_asset_directory("image", "Source") / "source.fit"
    target.unlink()
    backup = tmp_path / "repair-restart.fit"
    pixels = np.arange(4, dtype=np.int16).reshape(2, 2)
    fits.writeto(backup, pixels)
    request = RepairInput(
        expected_version=version,
        source=HostPathsSource(kind="host_paths", paths=[str(backup)]),
        idempotency_key="repair-interruption",
    )
    plan = repair_file(service, asset_id, file_id, request)
    accepted = repair_file(service, asset_id, file_id, request.model_copy(update={"confirmation": plan.confirmation}))
    with patch("astrophoto.services.media.repair._commit_repair", side_effect=KeyboardInterrupt), pytest.raises(KeyboardInterrupt):
        runner.jobs.pop(accepted.operation_id)(OperationControl(Event(), Event()))
    published = media_reading.read_managed_file_identity(service.files, service.files.build_storage_relative_key(target))
    if unconfirmed:
        mark_unconfirmed(service, accepted.operation_id)

    recover_startup(service)

    with isolated_transaction_manager.open_read_session() as session:
        asset = session.get(MediaAssetRecord, asset_id)
        media_file = session.get(ManagedFileRecord, file_id)
        row_version = asset.asset_row_version
        registered_fingerprint = dict(media_file.managed_file_registered_fingerprint)
    assert row_version == version + 1
    assert registered_fingerprint == published.encode_file_identity()
    assert np.array_equal(fits.getdata(target), pixels)
    assert operation_detail(service, accepted.operation_id).status == "completed"


def test_startup_recovery_removes_an_uncommitted_published_sequence_append(make_media, isolated_transaction_manager, tmp_path, fits_probe):
    service, runner = make_media()
    asset_id, _file_id, version = create_asset_file(
        isolated_transaction_manager,
        service.files,
        media_type="sequence",
        name="Ha",
        filename="Light_1.fit",
    )
    source = tmp_path / "Light_2.fit"
    source.write_bytes(b"FITS-CONTENT")
    plan = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(source)]),
            order="explicit",
            append_to=AppendTarget(asset_id=asset_id, expected_version=version),
        ),
    )
    accepted = commit(service, plan.preview_id, "interrupted-append")
    runner.jobs.pop(accepted.operation_id)
    item = plan.items[0]
    stored_filename = item.stored_filename
    stage_key = service.files.allocate_operation_stage_key(accepted.operation_id, item.source_index)
    _update_item(service, accepted.operation_id, item.source_index, stage="staging", intent={"stage_key": stage_key})
    staged = media_staging.stage_source_copy(
        service.files, source, operation_stage_key=stage_key, stage_budget_bytes=service.settings.max_upload_bytes
    )
    _update_item(
        service,
        accepted.operation_id,
        item.source_index,
        stage="staged",
        intent={"stage_key": stage_key, "stored_filename": stored_filename},
        result={"fingerprint": staged.staged_file_fingerprint},
    )
    published = media_publication.publish_staged_file(
        service.files,
        staged,
        asset_media_type="sequence",
        media_asset_name="Ha",
        stored_media_filename=stored_filename,
    )
    _update_item(
        service,
        accepted.operation_id,
        item.source_index,
        stage="published",
        result={"relative_key": published.published_relative_key, "fingerprint": published.published_file_fingerprint},
    )

    recover_startup(service)

    entries = dict(media_reading.list_asset_entries(service.files, "sequence", "Ha"))
    assert set(entries) == {"Light_1.fit"}
    with isolated_transaction_manager.open_read_session() as session:
        rows = list(session.scalars(select(ManagedFileRecord).where(ManagedFileRecord.media_asset_id == asset_id)))
        asset = session.get(MediaAssetRecord, asset_id)
        row_version = asset.asset_row_version
    assert len(rows) == 1
    assert row_version == version
    assert operation_detail(service, accepted.operation_id).status == "blocked"


def test_startup_recovery_removes_a_published_new_sequence_without_an_asset_row(
    make_media, isolated_transaction_manager, tmp_path, fits_probe
):
    service, runner = make_media()
    first = tmp_path / "001.fit"
    second = tmp_path / "002.fit"
    first.write_bytes(b"FRAME-1")
    second.write_bytes(b"FRAME-2")
    plan = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(first), str(second)]),
            order="explicit",
            name="Recovered",
        ),
    )
    accepted = commit(service, plan.preview_id, "interrupted-sequence")
    runner.jobs.pop(accepted.operation_id)
    first_item = plan.items[0]
    stage_key = service.files.allocate_asset_stage_key(accepted.operation_id, first_item.unit_index)
    _update_item(
        service,
        accepted.operation_id,
        first_item.source_index,
        stage="preparing",
        intent={"asset_stage_key": stage_key, "asset_name": "Recovered", "media_type": "sequence"},
    )
    stage = media_publication.create_asset_stage(
        service.files,
        accepted.operation_id,
        first_item.unit_index,
        "sequence",
        "Recovered",
        requested_stage_key=stage_key,
    )
    directory_identity = {
        "device": stage.stage_directory_identity.storage_device_id,
        "inode": stage.stage_directory_identity.storage_file_number,
    }
    _update_item(
        service,
        accepted.operation_id,
        first_item.source_index,
        stage="preparing",
        intent={"asset_stage_identity": directory_identity},
    )
    for item, path in zip(plan.items, (first, second), strict=True):
        file_stage_key = service.files.allocate_operation_stage_key(accepted.operation_id, item.source_index)
        _update_item(
            service,
            accepted.operation_id,
            item.source_index,
            stage="staging",
            intent={"asset_stage_key": stage_key, "asset_stage_identity": directory_identity, "stage_key": file_stage_key},
        )
        staged = media_staging.stage_source_copy(
            service.files, path, operation_stage_key=file_stage_key, stage_budget_bytes=service.settings.max_upload_bytes
        )
        _update_item(
            service,
            accepted.operation_id,
            item.source_index,
            stage="staging",
            intent={"stored_filename": item.stored_filename},
            result={"fingerprint": staged.staged_file_fingerprint},
        )
        stage = media_publication.add_staged_file(service.files, stage, staged, item.stored_filename)
        _update_item(service, accepted.operation_id, item.source_index, stage="staged")
    expected_entries = dict(stage.staged_file_entries)
    _update_item(
        service,
        accepted.operation_id,
        first_item.source_index,
        stage="publishing",
        intent={"expected_entries": {name: identity.encode_file_identity() for name, identity in expected_entries.items()}},
    )
    published = media_publication.publish_asset_stage(service.files, stage, expected_entries)
    for item in plan.items:
        _update_item(
            service,
            accepted.operation_id,
            item.source_index,
            stage="published",
            intent={"directory_key": published.published_relative_key, "asset_name": "Recovered"},
            result={"directory_key": published.published_relative_key},
        )

    recover_startup(service)

    assert media_reading.inspect_asset_entries(service.files, "sequence", "Recovered") is None, operation_detail(
        service, accepted.operation_id
    ).error
    with isolated_transaction_manager.open_read_session() as session:
        assert session.scalar(select(MediaAssetRecord.media_asset_id).where(MediaAssetRecord.media_asset_name == "Recovered")) is None
    assert operation_detail(service, accepted.operation_id).status == "blocked"


def test_recovery_keeps_a_replacement_without_historical_identity(make_media, tmp_path, fits_probe):
    runtime, _ = make_media()
    source = tmp_path / "a.fit"
    source.write_bytes(b"original")
    plan = preview(runtime, MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source)])))
    op = commit(runtime, plan.preview_id, "interrupted").operation_id
    key = runtime.files.allocate_operation_stage_key(op, 0)
    _update_item(runtime, op, 0, stage="staging", intent={"stage_key": key})
    media_staging.stage_source_copy(runtime.files, source, operation_stage_key=key, stage_budget_bytes=100)
    path = runtime.files.library_storage_root / key
    path.unlink()
    path.write_bytes(b"replacement")
    recover_startup(runtime)
    assert path.read_bytes() == b"replacement"
    assert operation_detail(runtime, op).cleanup_pending


def test_post_move_mismatch_requires_reconciliation(make_media, isolated_transaction_manager, tmp_path, monkeypatch):
    runtime, runner = make_media()
    asset_id, file_id, _, version, _ = create_two_frame_sequence(isolated_transaction_manager, runtime)
    impact = frame_deletion_impact(runtime, asset_id, file_id)
    accepted = delete_frame(
        runtime, asset_id, file_id, DeleteInput(expected_version=version, confirmation=impact.confirmation, idempotency_key="move-race")
    )
    replacement = tmp_path / "replacement.fit"
    replacement.write_bytes(b"replacement")
    rename = media_deletions.rename_without_replacement

    def swap(src, dst):
        replacement.replace(src)
        rename(src, dst)

    monkeypatch.setattr(media_deletions, "rename_without_replacement", swap)
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    assert operation_detail(runtime, accepted.operation_id).cleanup_pending
    recover_startup(runtime)
    assert operation_detail(runtime, accepted.operation_id).cleanup_pending
    assert runtime.assets.get(asset_id).file_count == 2
