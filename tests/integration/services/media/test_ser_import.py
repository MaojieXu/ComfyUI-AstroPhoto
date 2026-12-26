"""SER units share the Asset transaction, cancellation and retry paths."""

from pathlib import Path
from threading import Event

import av
import numpy
import pytest
from sqlalchemy import select

from astrophoto.database.models import MediaAssetRecord
from astrophoto.schemas.media import AssetExportRequestInput, ExportDestinationInput, HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.media.decoding import video
from astrophoto.services.media.decoding.ser import SER_HEADER_FORMAT
from astrophoto.services.media.exports.export import create_export_destination, schedule_asset_export
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.imports.retry import retry_import_operation
from astrophoto.services.media.receipts import read_export_receipt, read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState
from astrophoto.storage.media import staging


def create_video_clip(media_file_path: Path) -> Path:
    """Create a small grayscale AVI clip for SER import tests.

    Args:
        media_file_path: Destination path for the generated AVI clip.
    """
    with av.open(str(media_file_path), "w") as video_container_writer:
        video_encoder_stream = video_container_writer.add_stream("ffv1", rate=10)
        video_encoder_stream.width, video_encoder_stream.height, video_encoder_stream.pix_fmt = 48, 32, "gray"
        for video_frame_index in range(4):
            sample_video_frame = av.VideoFrame.from_ndarray(numpy.full((32, 48), video_frame_index, dtype="u1"), format="gray")
            video_container_writer.mux(video_encoder_stream.encode(sample_video_frame))
        video_container_writer.mux(video_encoder_stream.encode())
    return media_file_path


@pytest.mark.parametrize("should_defer_probe", [False, True])
def test_import_separate_videos_and_export(media_runtime_factory, tmp_path, should_defer_probe):
    """Ensure a picker selection and a pre-inspected video both publish portable SER files."""
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_paths = [create_video_clip(tmp_path / f"movie{source_video_index}.avi") for source_video_index in range(2)]
    import_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=list(map(str, source_file_paths)))),
        should_defer_probe=should_defer_probe,
    )
    assert [plan_item_record.stored_file_name for plan_item_record in import_preview_plan.import_plan_item_records] == [
        "movie0.ser",
        "movie1.ser",
    ]
    import_operation_id = commit_import_plan(
        media_runtime_service, import_preview_plan.import_preview_identifier, "two-videos"
    ).media_operation_identifier
    media_operation_runner.media_jobs_by_id.pop(import_operation_id)(MediaOperationControlState(Event(), Event()))
    import_operation_receipt = read_import_receipt(media_runtime_service, import_operation_id)
    assert import_operation_receipt.created_asset_count == 2
    asset_detail_record = media_runtime_service.asset_record_service.read_asset_detail(
        import_operation_receipt.created_unit_results[0].created_asset_identifier
    )
    export_destination_path = tmp_path / "output"
    export_destination_path.mkdir()
    export_destination_record = create_export_destination(
        media_runtime_service, ExportDestinationInput(directory=str(export_destination_path))
    )
    export_operation_id = schedule_asset_export(
        media_runtime_service,
        asset_detail_record.asset_record_identifier,
        AssetExportRequestInput(
            expected_version=asset_detail_record.asset_row_version,
            destination=export_destination_record.export_authorization_token,
            idempotency_key="video-export",
        ),
    ).media_operation_identifier
    media_operation_runner.media_jobs_by_id.pop(export_operation_id)(MediaOperationControlState(Event(), Event()))
    assert read_export_receipt(media_runtime_service, export_operation_id).operation_status_kind == "completed"
    (exported_ser_path,) = export_destination_path.rglob("*.ser")
    stored_video_directory = media_runtime_service.managed_media_paths.resolve_asset_directory(
        "video", asset_detail_record.asset_display_name
    )
    exported_ser_bytes = exported_ser_path.read_bytes()
    assert exported_ser_bytes == (stored_video_directory / exported_ser_path.name).read_bytes()
    assert exported_ser_bytes[SER_HEADER_FORMAT.size :] == b"".join(
        bytes([video_frame_index]) * (48 * 32) for video_frame_index in range(4)
    )


@pytest.mark.parametrize("should_cancel_operation", [True, False])
def test_interrupt_stream_and_retry(media_runtime_factory, isolated_transaction_manager, tmp_path, monkeypatch, should_cancel_operation):
    media_runtime_service, media_operation_runner = media_runtime_factory()
    source_file_path = create_video_clip(tmp_path / "source.avi")
    original_file_bytes = source_file_path.read_bytes()
    import_preview_plan = build_import_preview(
        media_runtime_service,
        MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=[str(source_file_path)])),
    )
    import_operation_id = commit_import_plan(
        media_runtime_service, import_preview_plan.import_preview_identifier, "interrupt"
    ).media_operation_identifier
    operation_control_state = MediaOperationControlState(Event(), Event())
    decode_video_frames = video._decode_video_frames

    def cancel_during_conversion(*operation_call_arguments):
        """Yield converted frames and request cancellation after the first frame.

        Args:
            operation_call_arguments: Arguments forwarded to the frame decoder.
        """
        for frame_byte_view in decode_video_frames(*operation_call_arguments):
            yield frame_byte_view
            operation_control_state.operation_cancel_event.set()

    with monkeypatch.context() as pytest_monkeypatch_context:
        if should_cancel_operation:
            pytest_monkeypatch_context.setattr(video, "_decode_video_frames", cancel_during_conversion)
        else:
            staging_file_writer = staging.write_staged_file
            pytest_monkeypatch_context.setattr(
                staging,
                "write_staged_file",
                lambda managed_media_paths, operation_stage_key, stage_write_callback, **staging_keyword_options: staging_file_writer(
                    managed_media_paths,
                    operation_stage_key,
                    stage_write_callback,
                    **{**staging_keyword_options, "stage_budget_bytes": SER_HEADER_FORMAT.size + 1},
                ),
            )
        media_operation_runner.media_jobs_by_id.pop(import_operation_id)(operation_control_state)
    import_operation_receipt = read_import_receipt(media_runtime_service, import_operation_id)
    assert import_operation_receipt.operation_status_kind == ("cancelled" if should_cancel_operation else "failed")
    assert source_file_path.read_bytes() == original_file_bytes and not list(
        media_runtime_service.managed_media_paths.library_storage_root.rglob("*.ser")
    )
    with isolated_transaction_manager.open_read_session() as database_read_session:
        assert database_read_session.scalar(select(MediaAssetRecord.media_asset_id)) is None
    if not should_cancel_operation:
        retry_import_operation(
            media_runtime_service,
            import_operation_id,
            RetryImportInput(unit_indices=[0], idempotency_key="retry"),
            operation_caller_scope="workbench",
        )
        media_operation_runner.media_jobs_by_id.pop(import_operation_id)(MediaOperationControlState(Event(), Event()))
        assert read_import_receipt(media_runtime_service, import_operation_id).created_asset_count == 1
