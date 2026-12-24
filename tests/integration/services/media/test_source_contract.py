from threading import Event

import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select
from tests.support.media import create_asset_file

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models.assets import ManagedFileRecord
from astrophoto.schemas.media import MediaImportInput, RetryImportInput
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.imports.retry import retry_import
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import publication


def test_conversion_retry_reselects_source_without_hashing(make_media, isolated_transaction_manager, tmp_path, monkeypatch):
    runtime, runner = make_media()
    path = tmp_path / "M31.png"
    Image.fromarray(np.arange(16, dtype=np.uint16).reshape(4, 4)).save(path)
    data = MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": [str(path)]}, notes="original")
    original = preview(runtime, data)
    assert original.allowed
    op = commit(runtime, original.preview_id, "png").operation_id

    def interrupt(*args, **kwargs):
        raise OSError("failed before publication")

    with monkeypatch.context() as patch:
        patch.setattr(publication, "publish_asset_stage", interrupt)
        runner.jobs[op](OperationControl(Event(), Event()))
    assert import_receipt(runtime, op).status == "failed"
    runtime._plans.clear()
    replacement = MediaImportInput(media_type="image", source=data.source, retry_for={"operation_id": op, "unit_index": 0})
    with pytest.raises(AstroPhotoError):
        preview(runtime, replacement, caller_scope="agent")
    plan = preview(runtime, replacement)
    selection = {"kind": "plan", "preview_id": plan.preview_id, "indices": [0]}
    with pytest.raises(AstroPhotoError) as exc:
        preview(runtime, MediaImportInput(media_type="image", source=selection, retry_for={"operation_id": op, "unit_index": 1}))
    assert exc.value.details["reason"] == "retry_target_changed"
    plan = preview(runtime, MediaImportInput(media_type="image", source=selection, notes="edited"))
    assert runtime._plans[plan.preview_id].request.retry_for == replacement.retry_for
    assert runtime._plans[plan.preview_id].request.notes == "original"
    retry_import(
        runtime, op, RetryImportInput(unit_indices=[0], idempotency_key="second", preview_id=plan.preview_id), caller_scope="workbench"
    )
    runner.jobs[op](OperationControl(Event(), Event()))
    assert import_receipt(runtime, op).created_count == 1
    with isolated_transaction_manager.open_read_session() as session:
        row = session.scalar(select(ManagedFileRecord))
        assert "source_sha256" not in row.managed_file_conversion
        assert set(row.managed_file_registered_fingerprint) == {"size_bytes", "modified_ns", "device", "inode"}


def test_library_plan_cannot_change_into_append_or_external_source(make_media, isolated_transaction_manager, fits_probe):
    runtime, runner = make_media()
    aid, _, version = create_asset_file(isolated_transaction_manager, runtime.files, name="Existing")
    target, _, v = create_asset_file(isolated_transaction_manager, runtime.files, media_type="sequence", name="Ha")
    directory = runtime.files.resolve_asset_directory("image", "Existing")
    for source in [
        {"kind": "host_paths", "paths": [str(directory / "source.fit")]},
        {"kind": "host_directory", "directory": str(directory)},
    ]:
        with pytest.raises(AstroPhotoError):
            preview(runtime, MediaImportInput(media_type="image", source=source))
    plan = preview(
        runtime,
        MediaImportInput(media_type="sequence", source={"kind": "images", "items": [{"asset_id": aid, "expected_version": version}]}),
    )
    with pytest.raises(AstroPhotoError):
        preview(
            runtime,
            MediaImportInput(
                media_type="sequence",
                source={"kind": "plan", "preview_id": plan.preview_id, "indices": [0]},
                append_to={"asset_id": target, "expected_version": v},
            ),
        )
    assert not runner.jobs


def test_palette_is_budgeted_before_expansion(make_media, tmp_path, monkeypatch):
    runtime, _ = make_media(RuntimeMediaSettings(max_decoded_bytes=4))
    path = tmp_path / "palette.png"
    Image.new("P", (8, 8)).save(path)

    def fail(*args, **kwargs):
        pytest.fail("Preflight must not expand pixels")

    monkeypatch.setattr(Image.Image, "convert", fail)
    result = preview(runtime, MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": [str(path)]}))
    assert not result.allowed and "decoded_memory_limit" in result.blockers


def test_calibration_confirmation_rechecks_selection_without_changing_sources(make_media, isolated_transaction_manager, fits_probe):
    from astrophoto.database.models.assets import MediaAssetRecord

    runtime, _ = make_media()
    images = []
    for name, state in (("Known", True), ("Other", None)):
        aid, _, v = create_asset_file(isolated_transaction_manager, runtime.files, name=name, filename=name + ".fit")
        with isolated_transaction_manager.open_write_transaction() as tx:
            tx.database_write_session.get(MediaAssetRecord, aid).is_asset_calibrated = state
        images.append({"asset_id": aid, "expected_version": v})
    plan = preview(runtime, MediaImportInput(media_type="sequence", source={"kind": "images", "items": images}))
    assert not plan.allowed and "confirm_calibrated" in plan.blockers
    selection = {"kind": "plan", "preview_id": plan.preview_id, "indices": [0, 1]}
    confirmed = preview(runtime, MediaImportInput(media_type="sequence", source=selection, is_calibrated=True))
    assert confirmed.allowed
    assert runtime.assets.get(aid).is_calibrated is None


def test_expired_export_target_is_removed(make_media, tmp_path):
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    from astrophoto.schemas.media import ExportDestinationInput
    from astrophoto.services.media.exports.export import export_destination

    runtime, _ = make_media()
    data = ExportDestinationInput(directory=str(tmp_path))
    token = export_destination(runtime, data).destination
    runtime._export_targets[token] = replace(runtime._export_targets[token], expires_at=datetime.now(UTC) - timedelta(seconds=1))
    fresh = export_destination(runtime, data)
    assert list(runtime._export_targets) == [fresh.destination]


def test_blocked_plan_and_changed_append_version_do_not_schedule(
    make_media, isolated_transaction_manager, tmp_path, fits_probe, monkeypatch
):
    from astrophoto.database.models.assets import MediaAssetRecord
    from astrophoto.services.media.runner import OperationQueueFull

    runtime, runner = make_media()
    target, _, version = create_asset_file(isolated_transaction_manager, runtime.files, media_type="sequence", name="Ha")
    path = tmp_path / "frame.fit"
    path.write_bytes(b"original")
    data = MediaImportInput(
        media_type="sequence",
        source={"kind": "host_paths", "paths": [str(path)]},
        append_to={"asset_id": target, "expected_version": version},
    )
    plan = preview(runtime, data)

    def full(*args):
        raise OperationQueueFull

    with monkeypatch.context() as patch:
        patch.setattr(runner, "submit", full)
        op = commit(runtime, plan.preview_id, "first-append").operation_id
    with isolated_transaction_manager.open_write_transaction() as tx:
        tx.database_write_session.get(MediaAssetRecord, target).asset_row_version += 1
    next_plan = preview(runtime, data.model_copy(update={"append_to": data.append_to.model_copy(update={"expected_version": version + 1})}))
    with pytest.raises(AstroPhotoError):
        retry_import(
            runtime,
            op,
            RetryImportInput(unit_indices=[0], preview_id=next_plan.preview_id, idempotency_key="other-version"),
            caller_scope="workbench",
        )
    assert not runner.jobs
    assert runtime.assets.get(target).file_count == 1
