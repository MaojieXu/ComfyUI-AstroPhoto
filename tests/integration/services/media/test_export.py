from shutil import copy2
from threading import Event
from unittest.mock import patch

from sqlalchemy import select
from tests.support.media import create_asset_file, create_two_frame_sequence, mark_unconfirmed

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.media_operations import MediaOperationItemRecord
from astrophoto.schemas.assets import DeleteInput
from astrophoto.schemas.media import (
    AppendTarget,
    ExportDestinationInput,
    ExportInput,
    ExportVerifyInput,
    HostPathsSource,
    MediaImportInput,
)
from astrophoto.services.media import operations
from astrophoto.services.media.deletion import delete, deletion_impact
from astrophoto.services.media.exports import export
from astrophoto.services.media.exports.export import export_asset, export_destination
from astrophoto.services.media.exports.verification import verify_export
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.receipts import export_receipt, import_receipt
from astrophoto.services.media.recovery.startup import recover_startup
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import reading as media_reading


def test_export_verify_and_delete_cover_every_frame_after_append_exceeds_plan_limit(
    make_media, isolated_transaction_manager, tmp_path, fits_probe
):
    service, runner = make_media(RuntimeMediaSettings(max_plan_items=2))
    asset_id, _, _, version, _ = create_two_frame_sequence(isolated_transaction_manager, service)
    third = tmp_path / "third.fit"
    third.write_bytes(b"THIRD-FRAME!")
    plan = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(third)]),
            append_to=AppendTarget(asset_id=asset_id, expected_version=version),
        ),
    )
    append = commit(service, plan.preview_id, "append-third")
    runner.jobs[append.operation_id](OperationControl(Event(), Event()))
    added = import_receipt(service, append.operation_id)
    assert added.file_count == 3 and added.row_version == version + 1

    destination = tmp_path / "exported"
    destination.mkdir()
    directory = ExportDestinationInput(directory=str(destination))
    target = export_destination(service, directory)
    exported = export_asset(
        service,
        asset_id,
        ExportInput(expected_version=added.row_version, destination=target.destination, idempotency_key="export-three"),
    )
    with patch.object(service.database, "open_write_transaction", wraps=service.database.open_write_transaction) as writes:
        runner.jobs.pop(exported.operation_id)(OperationControl(Event(), Event()))
    assert writes.call_count == 3 * 2 + 1  # Copying and progress per file, then completion.
    receipt = export_receipt(service, exported.operation_id)
    assert receipt.status == "completed"
    assert receipt.copied_count == receipt.file_count == receipt.processed == receipt.total == 3
    assert receipt.output_name == f"Source ({exported.operation_id})"
    output = destination / receipt.output_name
    expected = {"source.fit": b"FITS-CONTENT", "second.fit": b"SECOND-FRAME", "third.fit": third.read_bytes()}
    assert {path.name: path.read_bytes() for path in output.iterdir()} == expected

    mark_unconfirmed(service, exported.operation_id)
    renewed = export_destination(service, directory)
    verification = verify_export(service, exported.operation_id, ExportVerifyInput(destination=renewed.destination))
    assert verification.status == "queued"
    runner.jobs[verification.operation_id](OperationControl(Event(), Event()))
    verified = export_receipt(service, exported.operation_id)
    assert verified.status == "completed"
    assert verified.copied_count == verified.file_count == verified.processed == verified.total == 3
    assert verified.verified_bytes == sum(map(len, expected.values()))

    impact = deletion_impact(service, asset_id)
    assert impact.allowed and impact.managed_file_count == 3
    request = DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation, idempotency_key="delete-three")
    deletion = delete(service, asset_id, request)
    runner.jobs[deletion.operation_id](OperationControl(Event(), Event()))
    deleted = delete(service, asset_id, request)
    assert deleted.deleted and deleted.managed_file_count == 3 and not deleted.cleanup_pending
    assert media_reading.inspect_asset_entries(service.files, "sequence", "Source") is None
    with isolated_transaction_manager.open_read_session() as session:
        assert session.get(MediaAssetRecord, asset_id) is None
        assert session.scalar(select(ManagedFileRecord.managed_file_id).where(ManagedFileRecord.media_asset_id == asset_id)) is None
        stages = session.scalars(
            select(MediaOperationItemRecord.media_operation_item_stage).where(
                MediaOperationItemRecord.media_operation_id == deletion.operation_id
            )
        )
        assert list(stages) == ["committed"] * 3
    assert {path.name: path.read_bytes() for path in output.iterdir()} == expected


def test_export_copies_and_verifies_all_managed_files_to_runtime_destination(make_media, isolated_transaction_manager, tmp_path):
    service, runner = make_media()
    asset_id, _file_id, version = create_asset_file(isolated_transaction_manager, service.files)
    destination_root = tmp_path / "exported"
    destination_root.mkdir()
    destination = export_destination(service, ExportDestinationInput(directory=str(destination_root)))
    accepted = export_asset(
        service,
        asset_id,
        ExportInput(
            expected_version=version,
            destination=destination.destination,
            idempotency_key="export-asset",
        ),
    )

    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    receipt = export_receipt(service, accepted.operation_id)

    assert receipt.status == "completed"
    assert receipt.copied_count == receipt.file_count == 1
    assert receipt.verified_bytes == len(b"FITS-CONTENT")
    assert (destination_root / f"Source ({accepted.operation_id})" / "source.fit").read_bytes() == b"FITS-CONTENT"


def test_export_rolls_back_item_and_progress_together(make_media, isolated_transaction_manager, tmp_path, monkeypatch):
    service, runner = make_media()
    asset_id, _, _, version, _ = create_two_frame_sequence(isolated_transaction_manager, service)
    output = tmp_path / "out"
    output.mkdir()
    target = export_destination(service, ExportDestinationInput(directory=str(output)))
    op = export_asset(
        service, asset_id, ExportInput(expected_version=version, destination=target.destination, idempotency_key="progress")
    ).operation_id
    update = export.update_media_operation

    def fail_second_progress(session, operation_id, changes):
        result = update(session, operation_id, changes)
        if changes.get("processed") == 2:
            session.flush()
            raise OSError("progress write failed")
        return result

    monkeypatch.setattr(export, "update_media_operation", fail_second_progress)
    runner.jobs[op](OperationControl(Event(), Event()))
    receipt = export_receipt(service, op)
    assert receipt.status == "partial"
    assert receipt.copied_count == receipt.processed == 1
    assert receipt.verified_bytes == len(b"FITS-CONTENT")
    with isolated_transaction_manager.open_read_session() as session:
        assert session.get(MediaOperationItemRecord, (op, 0)).media_operation_item_stage == "committed"
        second = session.get(MediaOperationItemRecord, (op, 1))
        assert second.media_operation_item_stage == "copying" and not second.operation_item_receipt
    assert list(output.iterdir()) == []


def test_published_export_can_be_verified_after_first_completion_write_fails(
    make_media, isolated_transaction_manager, tmp_path, monkeypatch
):
    service, runner = make_media()
    asset_id, _, version = create_asset_file(isolated_transaction_manager, service.files)
    destination = tmp_path / "published"
    destination.mkdir()
    directory = ExportDestinationInput(directory=str(destination))
    target = export_destination(service, directory)
    accepted = export_asset(
        service, asset_id, ExportInput(expected_version=version, destination=target.destination, idempotency_key="export-write-failure")
    )
    operation_id = accepted.operation_id
    output = destination / f"Source ({operation_id})"
    published = output / "source.fit"
    update = operations.update_media_operation
    failed = False

    def fail_first_completion(session, current_id, changes):
        nonlocal failed
        result = update(session, current_id, changes)
        if current_id == operation_id and changes.get("status") == "completed" and not failed:
            assert published.read_bytes() == b"FITS-CONTENT"
            failed = True
            raise OSError("completion write failed after publication")
        return result

    monkeypatch.setattr(operations, "update_media_operation", fail_first_completion)
    runner.jobs.pop(operation_id)(OperationControl(Event(), Event()))
    receipt = export_receipt(service, operation_id)
    assert failed and receipt.operation_id == operation_id
    assert receipt.status == "unconfirmed" and receipt.can_verify_export
    assert receipt.output_name == output.name
    assert published.read_bytes() == b"FITS-CONTENT"

    recover_startup(service)
    renewed = export_destination(service, directory)
    verification = verify_export(service, operation_id, ExportVerifyInput(destination=renewed.destination))
    assert verification.operation_id == operation_id and verification.status == "queued"
    runner.jobs.pop(operation_id)(OperationControl(Event(), Event()))
    verified = export_receipt(service, operation_id)
    assert verified.status == "completed" and verified.output_name == output.name
    assert verified.verified_bytes == len(b"FITS-CONTENT")
    assert list(destination.iterdir()) == [output]
    assert published.read_bytes() == b"FITS-CONTENT"


def test_export_verification_after_restart_requires_recorded_copy_even_for_identical_content(
    make_media, isolated_transaction_manager, tmp_path
):
    service, runner = make_media()
    asset_id, _file_id, version = create_asset_file(isolated_transaction_manager, service.files)
    destination_root = tmp_path / "original-export"
    destination_root.mkdir()
    initial_destination = export_destination(service, ExportDestinationInput(directory=str(destination_root)))
    accepted = export_asset(
        service,
        asset_id,
        ExportInput(
            expected_version=version,
            destination=initial_destination.destination,
            idempotency_key="export-reconcile",
        ),
    )
    output = destination_root / f"Source ({accepted.operation_id})"
    output.mkdir()
    (output / "source.fit").write_bytes(b"FITS-CONTENT")
    runner.jobs.pop(accepted.operation_id)
    recover_startup(service)
    new_destination = export_destination(service, ExportDestinationInput(directory=str(destination_root)))

    verification = verify_export(
        service,
        accepted.operation_id,
        ExportVerifyInput(destination=new_destination.destination),
    )
    assert verification.status == "queued"
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    receipt = export_receipt(service, accepted.operation_id)
    assert receipt.status == "unconfirmed"
    assert receipt.error.reason_code == "operation_manifest_incomplete"
    assert receipt.copied_count == receipt.verified_bytes == receipt.processed == 0
    assert (output / "source.fit").read_bytes() == b"FITS-CONTENT"


def test_export_verification_rejects_identical_replacement_and_never_reexports(make_media, isolated_transaction_manager, tmp_path):
    service, runner = make_media()
    asset_id, _file_id, version = create_asset_file(isolated_transaction_manager, service.files)
    destination_root = tmp_path / "unknown-export"
    destination_root.mkdir()
    initial_destination = export_destination(service, ExportDestinationInput(directory=str(destination_root)))
    accepted = export_asset(
        service,
        asset_id,
        ExportInput(
            expected_version=version,
            destination=initial_destination.destination,
            idempotency_key="export-unknown",
        ),
    )
    output = destination_root / f"Source ({accepted.operation_id})"
    runner.jobs.pop(accepted.operation_id)(OperationControl(Event(), Event()))
    published = output / "source.fit"
    original = published.rename(tmp_path / "original.fit")
    copy2(original, published)
    replacement = media_reading.read_source_fingerprint(published)
    assert replacement.storage_file_number != original.stat().st_ino
    assert replacement.media_modified_ns == original.stat().st_mtime_ns
    mark_unconfirmed(service, accepted.operation_id)
    recover_startup(service)
    new_destination = export_destination(service, ExportDestinationInput(directory=str(destination_root)))

    verification = verify_export(
        service,
        accepted.operation_id,
        ExportVerifyInput(destination=new_destination.destination),
    )
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    receipt = export_receipt(service, accepted.operation_id)
    assert verification.kind == receipt.kind == "export"
    assert receipt.status == "unconfirmed"
    assert receipt.error.reason_code == "export_manifest_mismatch"
    assert media_reading.read_source_fingerprint(published) == replacement


def test_cancelled_export_never_publishes_final_directory(make_media, isolated_transaction_manager, tmp_path, monkeypatch):
    service, runner = make_media()
    asset_id, _, version = create_asset_file(isolated_transaction_manager, service.files)
    destination = tmp_path / "out"
    destination.mkdir()
    target = export_destination(service, ExportDestinationInput(directory=str(destination)))
    accepted = export_asset(
        service, asset_id, ExportInput(expected_version=version, destination=target.destination, idempotency_key="cancel-export")
    )
    event = Event()
    original = media_reading.copy_managed_file

    def copy_and_cancel(*args):
        copied = original(*args)
        assert not (destination / f"Source ({accepted.operation_id})").exists()
        event.set()
        return copied

    monkeypatch.setattr(media_reading, "copy_managed_file", copy_and_cancel)
    runner.jobs[accepted.operation_id](OperationControl(event, Event()))
    assert export_receipt(service, accepted.operation_id).status == "cancelled"
    assert list(destination.iterdir()) == []


def test_external_cleanup_pending_does_not_own_source(make_media, isolated_transaction_manager, tmp_path, monkeypatch):
    from pathlib import Path

    runtime, runner = make_media()
    asset_id, _, version = create_asset_file(isolated_transaction_manager, runtime.files)
    output = tmp_path / "out"
    output.mkdir()
    token = export_destination(runtime, ExportDestinationInput(directory=str(output)))
    op = export_asset(
        runtime, asset_id, ExportInput(expected_version=version, destination=token.destination, idempotency_key="cancel")
    ).operation_id
    event = Event()
    copy = media_reading.copy_managed_file

    def stop(*args):
        result = copy(*args)
        event.set()
        return result

    unlink = Path.unlink

    def busy(path, *args, **kwargs):
        if path.is_relative_to(output):
            raise PermissionError("busy")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(media_reading, "copy_managed_file", stop)
        patch.setattr(Path, "unlink", busy)
        runner.jobs[op](OperationControl(event, Event()))
    assert export_receipt(runtime, op).cleanup_pending
    assert deletion_impact(runtime, asset_id).allowed
    recover_startup(runtime)
    assert deletion_impact(runtime, asset_id).allowed
    assert list(output.rglob("source.fit"))


def test_export_admission_checks_identity_outside_write_transaction(
    make_media, isolated_transaction_manager, application_database_endpoint, tmp_path, monkeypatch
):
    from astrophoto.database.connection.engine import create_database_engine
    from astrophoto.storage.media import identity

    runtime, _ = make_media()
    asset_id, _, _, version, _ = create_two_frame_sequence(isolated_transaction_manager, runtime)
    destination = export_destination(runtime, ExportDestinationInput(directory=str(tmp_path)))
    reads = []
    original = identity.read_media_file_identity

    def track(path, **kwargs):
        """Track the transaction state during identity verification."""
        engine = create_database_engine(application_database_endpoint)
        try:
            with engine.begin() as other:
                blocked = not other.exec_driver_sql("SELECT pg_try_advisory_xact_lock(1095980111)").scalar_one()
        finally:
            engine.dispose()
        result = original(path, **kwargs)
        reads.append((result.media_size_bytes, blocked))
        return result

    monkeypatch.setattr(identity, "read_media_file_identity", track)
    export_asset(
        runtime, asset_id, ExportInput(expected_version=version, destination=destination.destination, idempotency_key="check-identity")
    )
    assert len(reads) == 2 and not any(blocked for _, blocked in reads), reads
