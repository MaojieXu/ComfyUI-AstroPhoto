from threading import Event
from unittest.mock import patch

import numpy as np
import pytest
import tifffile
from astropy.io import fits
from tests_new.integration.services.media.helpers import create_asset_file, create_two_frame_sequence

from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database.models.assets import Asset, ManagedFile
from astrophoto_new.database.models.media_operations import AssetOperation, AssetOperationItem
from astrophoto_new.schemas.media import HostPathsSource, RepairInput
from astrophoto_new.services.media import repair
from astrophoto_new.services.media.decoding.ser import HEADER, MAGIC
from astrophoto_new.services.media.receipts import operation_detail
from astrophoto_new.services.media.recovery.startup import recover_startup
from astrophoto_new.services.media.repair import repair_file
from astrophoto_new.services.media.runner import OperationControl
from astrophoto_new.storage.media import reading as media_reading


def _input(version, path):
    return RepairInput(expected_version=version, source=HostPathsSource(kind="host_paths", paths=[str(path)]), idempotency_key="repair")


def _accept(service, asset_id, file_id, data):
    preview = repair_file(service, asset_id, file_id, data)
    confirmed = data.model_copy(update={"confirmation": preview.confirmation})
    return repair_file(service, asset_id, file_id, confirmed)


def test_repair_converts_different_source_and_preserves_file_identity(make_media, database, tmp_path):
    service, runner = make_media()
    asset_id, file_id, version = create_asset_file(database, service.files)
    managed_path = service.files.asset_directory("image", "Source") / "source.fit"
    managed_path.unlink()
    backup = tmp_path / "different.tiff"
    pixels = np.arange(4, dtype=np.int16).reshape(2, 2)
    tifffile.imwrite(backup, pixels)
    original = backup.read_bytes()
    accepted = _accept(
        service,
        asset_id,
        file_id,
        RepairInput(
            expected_version=version,
            source=HostPathsSource(kind="host_paths", paths=[str(backup)]),
            idempotency_key="repair-file",
        ),
    )

    with patch.object(service.database, "write", wraps=service.database.write) as writes:
        runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))
    assert writes.call_count == 5  # Staging, staged, published, business commit, completion.

    with database.read() as session:
        asset = session.get(Asset, asset_id)
        media_file = session.get(ManagedFile, file_id)
        row_version = asset.row_version
        registered_fingerprint = dict(media_file.registered_fingerprint)
        assert media_file.size_bytes == managed_path.stat().st_size
        assert media_file.conversion["source_format"] == "tiff"
        assert media_file.media_properties == {"array_shape": [2, 2]}
    np.testing.assert_array_equal(fits.getdata(managed_path), pixels)
    assert backup.read_bytes() == original
    assert (
        registered_fingerprint
        == media_reading.inspect(service.files, service.files.asset_relative_key("image", "Source", "source.fit")).as_json()
    )
    assert row_version == version + 1
    assert operation_detail(service, accepted.operation_id).status == "completed"


def test_repair_recreates_a_missing_asset_directory(make_media, database, tmp_path):
    service, runner = make_media()
    asset_id, file_id, version = create_asset_file(database, service.files)
    managed_directory = service.files.asset_directory("image", "Source")
    (managed_directory / "source.fit").unlink()
    managed_directory.rmdir()
    backup = tmp_path / "backup-directory.fit"
    fits.writeto(backup, np.arange(4, dtype=np.int16).reshape(2, 2))
    accepted = _accept(
        service,
        asset_id,
        file_id,
        RepairInput(
            expected_version=version,
            source=HostPathsSource(kind="host_paths", paths=[str(backup)]),
            idempotency_key="repair-missing-directory",
        ),
    )

    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    np.testing.assert_array_equal(fits.getdata(managed_directory / "source.fit"), fits.getdata(backup))
    assert operation_detail(service, accepted.operation_id).status == "completed"


@pytest.mark.parametrize("cut", ["staged", "published", "committing", "committed"])
def test_real_repair_intent_survives_worker_interruption(make_media, database, tmp_path, monkeypatch, cut):
    class Interrupted(BaseException):
        pass

    runtime, runner = make_media()
    asset_id, file_id, version = create_asset_file(database, runtime.files)
    path = runtime.files.asset_directory("image", "Source") / "source.fit"
    path.unlink()
    backup = tmp_path / "original.fit"
    fits.writeto(backup, np.arange(4, dtype=np.int16).reshape(2, 2))
    op = _accept(
        runtime,
        asset_id,
        file_id,
        RepairInput(expected_version=version, source=HostPathsSource(kind="host_paths", paths=[str(backup)]), idempotency_key="repair"),
    ).operation_id

    def stop(*args, **kwargs):
        raise Interrupted

    if cut == "staged":
        monkeypatch.setattr(repair.media_publication, "publish", stop)
    elif cut == "published":
        original = repair.update_operation

        def after_publish(session, operation_id, changes):
            result = original(session, operation_id, changes)
            if changes.get("phase") == "committing":
                session.flush()
                raise Interrupted
            return result

        monkeypatch.setattr(repair, "update_operation", after_publish)
    elif cut == "committing":
        monkeypatch.setattr(repair, "_commit_repair", stop)
    else:
        monkeypatch.setattr(repair, "_finish_management_operation", stop)
    with pytest.raises(Interrupted):
        runner.jobs[op](OperationControl(Event(), Event()))
    if cut in ("published", "committing"):
        with database.read() as session:
            item = session.get(AssetOperationItem, (op, 0))
            phase = session.get(AssetOperation, op).phase
            assert (item.stage, phase) == (("staged", "publishing") if cut == "published" else ("published", "committing"))
            assert ("published_fingerprint" in item.intent) == (cut == "committing")
    monkeypatch.undo()
    recover_startup(runtime)
    receipt = operation_detail(runtime, op)
    assert not receipt.cleanup_pending
    assert receipt.status == ("blocked" if cut == "staged" else "completed")
    assert runtime.assets.get(asset_id).row_version == version + (cut != "staged")
    assert path.exists() == (cut != "staged")
    if cut != "staged":
        with database.read() as session:
            row = session.get(ManagedFile, file_id)
            assert row.size_bytes == path.stat().st_size
            assert row.media_properties == {"array_shape": [2, 2]}
            assert row.conversion["conversion_method"] == "to_fits"


@pytest.mark.parametrize("shape,dtype", [((2, 3), "int16"), ((3, 2), "int16"), ((2, 2), "uint16"), ((2, 2), "int32"), ((3, 2, 2), "int16")])
def test_repair_rejects_layout_mismatch(make_media, database, tmp_path, shape, dtype):
    runtime, runner = make_media()
    asset, file, version = create_asset_file(database, runtime.files)
    (runtime.files.asset_directory("image", "Source") / "source.fit").unlink()
    source = tmp_path / "wrong.fits"
    fits.writeto(source, np.zeros(shape, dtype=dtype))
    with pytest.raises(AstroPhotoError) as exc:
        repair_file(runtime, asset, file, _input(version, source))
    assert exc.value.details["reason"] == "repair_source_layout_mismatch"
    assert not runner.jobs


def test_repair_requires_missing_target_and_confirmation_bound_to_caller_and_source(make_media, database, tmp_path):
    runtime, runner = make_media()
    asset, file, version = create_asset_file(database, runtime.files)
    path = runtime.files.asset_directory("image", "Source") / "source.fit"
    source = tmp_path / "new.fits"
    fits.writeto(source, np.ones((2, 2), dtype=np.int16))
    data = _input(version, source)
    with pytest.raises(AstroPhotoError) as exc:
        repair_file(runtime, asset, file, data)
    assert exc.value.details["reason"] == "repair_target_not_missing"
    path.unlink()
    preview = repair_file(runtime, asset, file, data)
    assert preview.filename == "source.fit" and not path.exists()
    confirmed = data.model_copy(update={"confirmation": preview.confirmation})
    with pytest.raises(AstroPhotoError) as exc:
        repair_file(runtime, asset, file, confirmed, caller_scope="agent")
    assert exc.value.details["reason"] == "confirmation_invalid"
    source.write_bytes(b"changed")
    with pytest.raises(AstroPhotoError) as exc:
        repair_file(runtime, asset, file, confirmed)
    assert exc.value.details["reason"] == "confirmation_invalid"
    assert not runner.jobs


def test_repair_normalizes_ser_and_checks_frame_count(make_media, database, tmp_path):
    runtime, runner = make_media()
    asset, file, version = create_asset_file(database, runtime.files, media_type="video", filename="source.ser")
    path = runtime.files.asset_directory("video", "Source") / "source.ser"
    path.unlink()
    with database.write() as tx:
        row = tx.session.get(ManagedFile, file)
        row.file_format = "ser"
        row.sample_type = "uint8"
        row.bit_depth = 8
        row.media_properties = {"frame_count": 2, "container": "ser"}
    source = tmp_path / "camera.ser"
    data = _input(version, source)
    for count in (1, 2):
        header = HEADER.pack(MAGIC, 0, 0, 0, 2, 2, 8, count, b"observer", 0, 0)
        source.write_bytes(header + bytes(range(count * 4)))
        if count == 1:
            with pytest.raises(AstroPhotoError) as exc:
                repair_file(runtime, asset, file, data)
            assert exc.value.details["reason"] == "repair_source_layout_mismatch"
    op = _accept(runtime, asset, file, data)
    runner.jobs[op.operation_id](OperationControl(Event(), Event()))
    assert operation_detail(runtime, op.operation_id).status == "completed"
    assert b"observer" not in path.read_bytes() and b"observer" in source.read_bytes()
    assert path.read_bytes()[HEADER.size :] == bytes(range(8))


def test_repair_preserves_sequence_position_and_exclusion(make_media, database, tmp_path):
    runtime, runner = make_media()
    asset, first, second, version, path = create_two_frame_sequence(database, runtime)
    with database.write() as tx:
        tx.session.get(ManagedFile, second).excluded = True
    path.unlink()
    source = tmp_path / "frame.fit"
    fits.writeto(source, np.ones((2, 2), dtype=np.int16))
    op = _accept(runtime, asset, second, _input(version, source))
    runner.jobs[op.operation_id](OperationControl(Event(), Event()))
    assert operation_detail(runtime, op.operation_id).status == "completed"
    with database.read() as session:
        row = session.get(ManagedFile, second)
        assert row.asset_id == asset and row.position == 1 and row.excluded
        assert session.get(ManagedFile, first).position == 0


@pytest.mark.parametrize("change", ["source", "target", "replaced_after_publish"])
def test_repair_does_not_accept_changed_source_or_overwrite_another_file(make_media, database, tmp_path, change):
    runtime, runner = make_media()
    asset, file, version = create_asset_file(database, runtime.files)
    path = runtime.files.asset_directory("image", "Source") / "source.fit"
    path.unlink()
    source = tmp_path / "new.fit"
    fits.writeto(source, np.ones((2, 2), dtype=np.int16))
    op = _accept(runtime, asset, file, _input(version, source))
    if change == "replaced_after_publish":
        with patch.object(repair, "_commit_repair", side_effect=KeyboardInterrupt), pytest.raises(KeyboardInterrupt):
            runner.jobs[op.operation_id](OperationControl(Event(), Event()))
        path.write_bytes(b"unrelated")
        recover_startup(runtime)
    else:
        (source if change == "source" else path).write_bytes(b"unrelated")
        runner.jobs[op.operation_id](OperationControl(Event(), Event()))
    assert operation_detail(runtime, op.operation_id).status in ("blocked", "failed")
    assert runtime.assets.get(asset).row_version == version
    if change == "source":
        assert not path.exists()
    else:
        assert path.read_bytes() == b"unrelated"
