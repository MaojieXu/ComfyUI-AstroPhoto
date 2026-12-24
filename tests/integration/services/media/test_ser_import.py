"""SER units share the Asset transaction, cancellation and retry paths."""

from threading import Event

import av
import numpy as np
import pytest
from sqlalchemy import select

from astrophoto.database.models import MediaAssetRecord
from astrophoto.schemas.media import ExportDestinationInput, ExportInput, HostPathsSource, MediaImportInput, RetryImportInput
from astrophoto.services.media.decoding import video
from astrophoto.services.media.exports.export import export_asset, export_destination
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.imports.retry import retry_import
from astrophoto.services.media.receipts import export_receipt, import_receipt
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import staging


def clip(path):
    with av.open(str(path), "w") as container:
        stream = container.add_stream("ffv1", rate=10)
        stream.width, stream.height, stream.pix_fmt = 48, 32, "gray"
        for i in range(4):
            frame = av.VideoFrame.from_ndarray(np.full((32, 48), i, dtype="u1"), format="gray")
            for pkt in stream.encode(frame):
                container.mux(pkt)
        for pkt in stream.encode():
            container.mux(pkt)
    return path


def test_import_separate_videos_and_export(make_media, isolated_transaction_manager, tmp_path):
    svc, runner = make_media()
    paths = [clip(tmp_path / f"movie{i}.avi") for i in range(2)]
    plan = preview(
        svc,
        MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=list(map(str, paths)))),
    )
    assert [i.stored_filename for i in plan.items] == ["movie0.ser", "movie1.ser"]
    op = commit(svc, plan.preview_id, "two-videos").operation_id
    runner.jobs.pop(op)(OperationControl(Event(), Event()))
    receipt = import_receipt(svc, op)
    assert receipt.created_count == 2
    detail = svc.assets.get(receipt.created[0].asset_id)
    dest = tmp_path / "output"
    dest.mkdir()
    target = export_destination(svc, ExportDestinationInput(directory=str(dest)))
    export = export_asset(
        svc, detail.id, ExportInput(expected_version=detail.row_version, destination=target.destination, idempotency_key="video-export")
    )
    runner.jobs.pop(export.operation_id)(OperationControl(Event(), Event()))
    assert export_receipt(svc, export.operation_id).status == "completed"
    (output,) = dest.rglob("*.ser")
    assert output.read_bytes() == (svc.files.resolve_asset_directory("video", detail.name) / output.name).read_bytes()
    assert output.read_bytes()[178:] == b"".join(bytes([i]) * 1536 for i in range(4))


@pytest.mark.parametrize("cancel", [True, False])
def test_interrupt_stream_and_retry(make_media, isolated_transaction_manager, tmp_path, monkeypatch, cancel):
    svc, runner = make_media()
    source = clip(tmp_path / "source.avi")
    original = source.read_bytes()
    plan = preview(svc, MediaImportInput(media_type="video", source=HostPathsSource(kind="host_paths", paths=[str(source)])))
    op = commit(svc, plan.preview_id, "interrupt").operation_id
    control = OperationControl(Event(), Event())
    frames = video._frames

    def interrupt(*args):
        for frame in frames(*args):
            yield frame
            control.cancel_requested.set()

    with monkeypatch.context() as patch:
        if cancel:
            patch.setattr(video, "_frames", interrupt)
        else:
            stage = staging.write_staged_file
            patch.setattr(staging, "write_staged_file", lambda paths, key, writer, **kw: stage(paths, key, writer, stage_budget_bytes=179))
        runner.jobs.pop(op)(control)
    receipt = import_receipt(svc, op)
    assert receipt.status == ("cancelled" if cancel else "failed")
    assert source.read_bytes() == original and not list(svc.files.library_storage_root.rglob("*.ser"))
    with isolated_transaction_manager.open_read_session() as db:
        assert db.scalar(select(MediaAssetRecord.media_asset_id)) is None
    if not cancel:
        retry_import(svc, op, RetryImportInput(unit_indices=[0], idempotency_key="retry"), caller_scope="workbench")
        runner.jobs.pop(op)(OperationControl(Event(), Event()))
        assert import_receipt(svc, op).created_count == 1
