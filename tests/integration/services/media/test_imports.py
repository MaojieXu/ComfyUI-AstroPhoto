from threading import Event
from unittest.mock import patch

from sqlalchemy import select
from tests.support.media import create_asset_file

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models.assets import AssetSourceRecord, ManagedFileRecord
from astrophoto.schemas.assets import CaptureFieldsInput
from astrophoto.schemas.media import (
    AppendTarget,
    HostPathsSource,
    LibraryImagesSource,
    MediaImportInput,
    PlanSelectionSource,
    SequenceFrameSource,
)
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.receipts import import_receipt, operation_detail
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import publication as media_publication
from astrophoto.storage.media import reading as media_reading


def test_fits_preflight_commit_and_task_receipt_create_one_managed_asset(make_media, tmp_path, fits_probe):
    source = tmp_path / "M 31.fit"
    source.write_bytes(b"FITS-CONTENT")
    service, runner = make_media()

    plan = preview(
        service,
        MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source)])),
    )
    assert plan.state == "ready"
    assert plan.allowed
    assert plan.planned_asset_count == 1
    assert plan.items[0].stored_filename == "M 31.fit"

    accepted = commit(service, plan.preview_id, "import-m31")
    assert accepted.status == "queued"
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    receipt = import_receipt(service, accepted.operation_id)
    assert receipt.status == "completed"
    assert receipt.created_count == 1
    assert receipt.failed_count == 0
    assert receipt.remaining == []
    assert receipt.created[0].media_type == "image"
    assert receipt.created[0].file_count == 1
    detail = service.assets.get(receipt.created[0].asset_id)
    assert detail.name == "M 31"
    assert detail.file_count == 1
    assert detail.origin == "imported"


def test_sequence_import_preserves_one_asset_with_ordered_file_identities(make_media, isolated_transaction_manager, tmp_path, fits_probe):
    first = tmp_path / "Light_1.fit"
    second = tmp_path / "Light_2.fit"
    first.write_bytes(b"FIRST-FRAME")
    second.write_bytes(b"SECOND-FRAME")
    service, runner = make_media()
    plan = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(first), str(second)]),
            name="Ordered Lights",
            capture_fields=CaptureFieldsInput(captured_at="2026-12-01T23:45:00.123456+08:00"),
            order="explicit",
        ),
    )
    accepted = commit(service, plan.preview_id, "ordered-sequence")
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    receipt = import_receipt(service, accepted.operation_id)
    asset_id = receipt.created[0].asset_id

    with isolated_transaction_manager.open_read_session() as session:
        rows = list(
            session.scalars(
                select(ManagedFileRecord)
                .where(ManagedFileRecord.media_asset_id == asset_id)
                .order_by(ManagedFileRecord.managed_file_position)
            )
        )
        frame_id = rows[1].managed_file_id
        row_data = [
            (
                row.managed_file_position,
                row.managed_file_original_filename,
                row.managed_file_stored_filename,
                row.managed_file_registered_fingerprint,
            )
            for row in rows
        ]
    detail = service.assets.get(asset_id)
    assert receipt.created_count == 1
    assert receipt.created[0].media_type == "sequence"
    frame = SequenceFrameSource(kind="sequence_frame", asset_id=asset_id, expected_version=detail.row_version, file_id=frame_id)
    initial = preview(service, MediaImportInput(media_type="image", source=frame))
    assert "captured_at" not in initial.initial_values.model_dump(exclude_unset=True).get("capture_fields", {})
    final = preview(
        service,
        MediaImportInput(
            media_type="image",
            source=frame,
            capture_fields=CaptureFieldsInput(captured_at="2026-12-02T00:45:00.654321+08:00"),
        ),
    )
    copied = commit(service, final.preview_id, "copy-with-offset")
    runner.jobs[copied.operation_id](OperationControl(Event(), Event()))
    copy_id = import_receipt(service, copied.operation_id).created[0].asset_id
    assert service.assets.get(copy_id).captured_at == "2026-12-01T16:45:00.654321Z"
    assert receipt.created[0].file_count == detail.file_count == len(rows) == 2
    assert [position for position, _, _, _ in row_data] == [0, 1]
    assert [original for _, original, _, _ in row_data] == ["Light_1.fit", "Light_2.fit"]
    for path, (_, _, stored_filename, expected_identity) in zip((first, second), row_data, strict=True):
        stored = service.files.resolve_asset_directory("sequence", "Ordered Lights") / stored_filename
        assert stored.read_bytes() == path.read_bytes()
        assert (
            media_reading.read_managed_file_identity(
                service.files, service.files.build_asset_relative_key("sequence", "Ordered Lights", stored_filename)
            ).encode_file_identity()
            == expected_identity
        )


def test_video_ser_import_registers_one_standardized_file(make_media, tmp_path):
    import struct

    source = tmp_path / "capture.ser"
    header = struct.pack("<14s7I120sQQ", b"LUCAM-RECORDER", 0, 8, 0, 2, 2, 8, 3, b"observer", 0, 0)
    source.write_bytes(header + bytes(range(12)))
    service, runner = make_media()
    plan = preview(
        service,
        MediaImportInput(
            media_type="video",
            source=HostPathsSource(kind="host_paths", paths=[str(source)]),
            name="Raw Capture",
        ),
    )
    accepted = commit(service, plan.preview_id, "raw-video")
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    receipt = import_receipt(service, accepted.operation_id)
    asset_id = receipt.created[0].asset_id
    detail = service.assets.get(asset_id)

    assert receipt.created_count == 1
    assert receipt.created[0].media_type == detail.media_type == "video"
    assert receipt.created[0].file_count == detail.file_count == 1
    stored = (service.files.resolve_asset_directory("video", "Raw Capture") / "capture.ser").read_bytes()
    assert stored[178:] == bytes(range(12)) and stored[18:22] == bytes(4)
    assert b"observer" not in stored and source.read_bytes() == header + bytes(range(12))


def test_preflight_rejects_a_source_that_changes_before_publication(make_media, tmp_path, fits_probe):
    source = tmp_path / "Light.fit"
    source.write_bytes(b"FITS-CONTENT")
    service, runner = make_media()
    plan = preview(service, MediaImportInput(media_type="image", source=HostPathsSource(kind="host_paths", paths=[str(source)])))
    accepted = commit(service, plan.preview_id, "changed-source")
    source.write_bytes(b"replacement")

    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    receipt = import_receipt(service, accepted.operation_id)
    assert receipt.status == "failed"
    assert receipt.created_count == 0
    assert receipt.failed_count == 1
    assert receipt.remaining == []


def test_library_images_copy_prefills_common_values_and_records_provenance(make_media, isolated_transaction_manager, fits_probe):
    service, runner = make_media()
    source_id, _file_id, source_version = create_asset_file(isolated_transaction_manager, service.files)

    plan = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=LibraryImagesSource(
                kind="images",
                items=[{"asset_id": source_id, "expected_version": source_version}],
            ),
            name="Stack",
        ),
    )

    assert plan.allowed
    assert plan.initial_values is not None
    assert plan.initial_values.frame_type == "light"
    assert plan.initial_values.capture_fields.exposure_s == 300
    assert plan.prefill_sources[0].asset_id == source_id
    accepted = commit(service, plan.preview_id, "library-copy")
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    receipt = import_receipt(service, accepted.operation_id)
    copied_id = receipt.created[0].asset_id
    assert service.assets.get(copied_id).origin == "library_copy"
    with isolated_transaction_manager.open_read_session() as session:
        provenance = list(session.scalars(select(AssetSourceRecord).where(AssetSourceRecord.result_asset_id == copied_id)))
        provenance_sources = [(row.source_asset_id, row.source_file_id) for row in provenance]
    assert len(provenance) == 1
    assert provenance_sources[0][0] == source_id


def test_library_copy_reads_once_per_checkpoint_and_checks_each_file(make_media, isolated_transaction_manager, fits_probe):
    service, runner = make_media(RuntimeMediaSettings(import_checkpoint_files=2))
    items = []
    for i in range(5):
        asset_id, _, version = create_asset_file(isolated_transaction_manager, service.files, name=f"Image{i}", filename=f"file{i}.fit")
        items.append({"asset_id": asset_id, "expected_version": version})
    source = LibraryImagesSource(kind="images", items=items)
    for name in ("Original", "Replaced"):
        plan = preview(service, MediaImportInput(media_type="sequence", source=source, name=name))
        assert plan.allowed
        op = commit(service, plan.preview_id, name).operation_id
        if name == "Replaced":
            (service.files.resolve_asset_directory("image", "Image3") / "file3.fit").write_bytes(b"wrong pixels")
        with patch.object(isolated_transaction_manager, "open_read_session", wraps=isolated_transaction_manager.open_read_session) as reads:
            runner.jobs[op](OperationControl(Event(), Event()))
        result = import_receipt(service, op)
        if name == "Original":
            # One cancellation read, three bounded source snapshots and no completion reread.
            assert reads.call_count <= 4
            assert result.created[0].file_count == 5
        else:
            assert result.status == "failed"
            assert not service.files.resolve_asset_directory("sequence", name).exists()


def test_sequence_append_adds_files_to_existing_asset_once(make_media, isolated_transaction_manager, tmp_path, fits_probe):
    service, runner = make_media()
    sequence_id, _file_id, version = create_asset_file(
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
            append_to=AppendTarget(asset_id=sequence_id, expected_version=version),
        ),
    )

    assert plan.allowed
    assert plan.planned_asset_count == 0
    assert plan.append_to == {
        "asset_id": sequence_id,
        "expected_version": version,
        "before_count": 1,
        "added_count": 1,
        "after_count": 2,
    }
    accepted = commit(service, plan.preview_id, "append-ha")
    pending = import_receipt(service, accepted.operation_id)
    assert pending.expected_version == version
    assert pending.added_count is None
    assert pending.file_count is None
    assert pending.row_version is None
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    receipt = import_receipt(service, accepted.operation_id)
    assert receipt.added_count == 1
    assert receipt.file_count == 2
    assert receipt.row_version == version + 1
    assert service.assets.get(sequence_id).file_count == 2


def test_plan_selection_rechecks_only_selected_original_sources(make_media, tmp_path, fits_probe):
    first = tmp_path / "Light_1.fit"
    second = tmp_path / "Light_2.fit"
    first.write_bytes(b"FITS-CONTENT")
    second.write_bytes(b"FITS-CONTENT")
    service, _runner = make_media()
    original = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(first), str(second)]),
            order="explicit",
        ),
    )

    revised = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=PlanSelectionSource(kind="plan", preview_id=original.preview_id, indices=[1]),
            order="explicit",
        ),
    )

    assert revised.allowed
    assert revised.input_file_count == 1
    assert revised.items[0].name == "Light_2.fit"


def test_append_rollback_keeps_replaced_file(make_media, isolated_transaction_manager, tmp_path, monkeypatch, fits_probe):
    service, runner = make_media()
    asset_id, _, version = create_asset_file(isolated_transaction_manager, service.files, media_type="sequence")
    paths = [tmp_path / name for name in ("a.fit", "b.fit")]
    for source in paths:
        source.write_bytes(b"FITS-CONTENT")
    plan = preview(
        service,
        MediaImportInput(
            media_type="sequence",
            source=HostPathsSource(kind="host_paths", paths=[str(p) for p in paths]),
            append_to=AppendTarget(asset_id=asset_id, expected_version=version),
        ),
    )
    publish = media_publication.publish_staged_file
    replaced = service.files.resolve_asset_directory("sequence", "Source") / "a.fit"

    def racing_publish(*args, **kwargs):
        if kwargs["stored_media_filename"] == "b.fit":
            replaced.write_bytes(b"externally replaced")
            raise OSError("second publication failed")
        return publish(*args, **kwargs)

    monkeypatch.setattr(media_publication, "publish_staged_file", racing_publish)
    accepted = commit(service, plan.preview_id, "append-replacement")
    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    assert replaced.read_bytes() == b"externally replaced"
    assert operation_detail(service, accepted.operation_id).cleanup_pending
