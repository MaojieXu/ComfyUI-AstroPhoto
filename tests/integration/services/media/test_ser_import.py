"""SER units share the Asset transaction, cancellation and retry paths."""

from threading import Event

import av
import numpy as np
import pytest
from sqlalchemy import select

from astrophoto.database.models import MediaAssetRecord
from astrophoto.schemas.media import ExportDestinationInput, ExportInput, HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.media.decoding import video
from astrophoto.services.media.exports.export import create_export_destination, schedule_asset_export
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import read_export_receipt, read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import staging


def create_video_clip(media_file_path):
    """Create a small grayscale AVI clip for SER import tests.

    Args:
        media_file_path: Destination path for the generated AVI clip.
    """
    with av.open(str(media_file_path), "w") as media_container_reader:
        source_stream_handle = media_container_reader.add_stream("ffv1", rate=10)
        source_stream_handle.width, source_stream_handle.height, source_stream_handle.pix_fmt = 48, 32, "gray"
        for i in range(4):
            decoded_video_frame = av.VideoFrame.from_ndarray(np.full((32, 48), i, dtype="u1"), format="gray")
            for encoded_video_packet in source_stream_handle.encode(decoded_video_frame):
                media_container_reader.mux(encoded_video_packet)
        for encoded_video_packet in source_stream_handle.encode():
            media_container_reader.mux(encoded_video_packet)
    return media_file_path


def test_import_separate_videos_and_export(media_runtime_factory, isolated_transaction_manager, tmp_path):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_paths = [create_video_clip(tmp_path / f"movie{i}.avi") for i in range(2)]
    import_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=list(map(str, source_file_paths)))),
    )
    assert [i.stored_filename for i in import_preview_plan.items] == ["movie0.ser", "movie1.ser"]
    media_operation_record = commit_import_plan(media_runtime_service, import_preview_plan.preview_id, "two-videos").operation_id
    media_operation_runner.media_jobs_by_id.pop(media_operation_record)(MediaOperationControlState(Event(), Event()))
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_record)
    assert media_operation_receipt.created_count == 2
    asset_detail_record = media_runtime_service.asset_record_service.read_asset_detail(media_operation_receipt.created[0].asset_id)
    export_destination_path = tmp_path / "output"
    export_destination_path.mkdir()
    export_target_token = create_export_destination(media_runtime_service, ExportDestinationInput(directory=str(export_destination_path)))
    export_operation_record = schedule_asset_export(
        media_runtime_service,
        asset_detail_record.id,
        ExportInput(
            expected_version=asset_detail_record.row_version, destination=export_target_token.destination, idempotency_key="video-export"
        ),
    )
    media_operation_runner.media_jobs_by_id.pop(export_operation_record.operation_id)(MediaOperationControlState(Event(), Event()))
    assert read_export_receipt(media_runtime_service, export_operation_record.operation_id).status == "completed"
    (exported_ser_path,) = export_destination_path.rglob("*.ser")
    assert (
        exported_ser_path.read_bytes()
        == (
            media_runtime_service.managed_media_paths.resolve_asset_directory("video", asset_detail_record.name) / exported_ser_path.name
        ).read_bytes()
    )
    assert exported_ser_path.read_bytes()[178:] == b"".join(bytes([i]) * 1536 for i in range(4))


@pytest.mark.parametrize("should_cancel_operation", [True, False])
def test_interrupt_stream_and_retry(media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch, should_cancel_operation):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_path = create_video_clip(tmp_path / "source.avi")
    original_file_bytes = source_file_path.read_bytes()
    import_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    media_operation_record = commit_import_plan(media_runtime_service, import_preview_plan.preview_id, "interrupt").operation_id
    operation_control_state = MediaOperationControlState(Event(), Event())
    decode_video_frames = video._decode_video_frames

    def cancel_during_conversion(*operation_call_arguments):
        """Yield converted frames and request cancellation after the first frame.

        Args:
            operation_call_arguments: Arguments forwarded to the frame decoder.
        """
        for decoded_video_frame in decode_video_frames(*operation_call_arguments):
            yield decoded_video_frame
            operation_control_state.operation_cancel_event.set()

    with monkeypatch.context() as pytest_monkeypatch_context:
        if should_cancel_operation:
            pytest_monkeypatch_context.setattr(video, "_decode_video_frames", cancel_during_conversion)
        else:
            staging_file_writer = staging.write_staged_file
            pytest_monkeypatch_context.setattr(
                staging,
                "write_staged_file",
                lambda source_file_paths, storage_relative_key, output_payload_writer, **staging_keyword_options: staging_file_writer(
                    source_file_paths,
                    storage_relative_key,
                    output_payload_writer,
                    stage_budget_bytes=179,
                ),
            )
        media_operation_runner.media_jobs_by_id.pop(media_operation_record)(operation_control_state)
    media_operation_receipt = read_import_receipt(media_runtime_service, media_operation_record)
    assert media_operation_receipt.status == ("cancelled" if should_cancel_operation else "failed")
    assert source_file_path.read_bytes() == original_file_bytes and not list(
        media_runtime_service.managed_media_paths.library_storage_root.rglob("*.ser")
    )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert database_read_session.scalar(select(MediaAssetRecord.media_asset_id)) is None
    if not should_cancel_operation:
        retry_import_operation(
            media_runtime_service,
            media_operation_record,
            RetryImportInput(unit_indices=[0], idempotency_key="retry"),
            operation_caller_scope="workbench",
        )
        media_operation_runner.media_jobs_by_id.pop(media_operation_record)(MediaOperationControlState(Event(), Event()))
        assert read_import_receipt(media_runtime_service, media_operation_record).created_count == 1
