from threading import Event

import pytest
from tests_new.integration.services.media.helpers import create_asset_file

from astrophoto_new.database.models.assets import Asset, ManagedFile
from astrophoto_new.schemas.media import HostPathsSource, RepairInput
from astrophoto_new.services.media import repair
from astrophoto_new.services.media.receipts import operation_detail
from astrophoto_new.services.media.recovery.startup import recover_startup
from astrophoto_new.services.media.repair import repair_file
from astrophoto_new.services.media.runner import OperationControl
from astrophoto_new.storage.media import reading as media_reading


def test_repair_restores_only_the_registered_missing_file_content(make_media, database, tmp_path):
    service, runner = make_media()
    asset_id, file_id, version = create_asset_file(database, service.files)
    managed_path = service.files.asset_directory("image", "Source") / "source.fit"
    managed_path.unlink()
    backup = tmp_path / "backup.fit"
    backup.write_bytes(b"FITS-CONTENT")
    accepted = repair_file(
        service,
        asset_id,
        file_id,
        RepairInput(
            expected_version=version,
            source=HostPathsSource(kind="host_paths", paths=[str(backup)]),
            idempotency_key="repair-file",
        ),
    )

    runner.jobs[accepted.operation_id](OperationControl(Event(), Event()))

    with database.read() as session:
        asset = session.get(Asset, asset_id)
        media_file = session.get(ManagedFile, file_id)
        row_version = asset.row_version
        registered_fingerprint = dict(media_file.registered_fingerprint)
    assert managed_path.read_bytes() == backup.read_bytes()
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
    backup.write_bytes(b"FITS-CONTENT")
    accepted = repair_file(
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

    assert (managed_directory / "source.fit").read_bytes() == backup.read_bytes()
    assert operation_detail(service, accepted.operation_id).status == "completed"


@pytest.mark.parametrize("cut", ["staged", "published", "committed"])
def test_real_repair_intent_survives_worker_interruption(make_media, database, tmp_path, monkeypatch, cut):
    class Interrupted(BaseException):
        pass

    runtime, runner = make_media()
    asset_id, file_id, version = create_asset_file(database, runtime.files)
    path = runtime.files.asset_directory("image", "Source") / "source.fit"
    path.unlink()
    backup = tmp_path / "original.fit"
    backup.write_bytes(b"FITS-CONTENT")
    op = repair_file(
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
        original = repair._update_item

        def after_publish(*args, **kwargs):
            if kwargs["stage"] == "published":
                raise Interrupted
            return original(*args, **kwargs)

        monkeypatch.setattr(repair, "_update_item", after_publish)
    else:
        monkeypatch.setattr(repair, "_finish_management_operation", stop)
    with pytest.raises(Interrupted):
        runner.jobs[op](OperationControl(Event(), Event()))
    recover_startup(runtime)
    receipt = operation_detail(runtime, op)
    assert not receipt.cleanup_pending
    assert receipt.status == ("blocked" if cut == "staged" else "completed")
    assert runtime.assets.get(asset_id).row_version == version + (cut != "staged")
    assert path.exists() == (cut != "staged")
