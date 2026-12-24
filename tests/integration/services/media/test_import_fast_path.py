"""Safety and accounting at the new-asset publish boundary."""

import os
from threading import Event
from unittest.mock import patch

import numpy as np
import pytest
from astropy.io import fits
from sqlalchemy import select

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.database.models import ManagedFileRecord, MediaOperationItemRecord
from astrophoto.schemas.media import HostDirectorySource, HostPathsSource, MediaImportInput
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.recovery.imports import _recover_import_operation
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import directories, identity, publication, staging


def schedule(make_media, tmp_path, kind="sequence", count=5):
    media, runner = make_media(RuntimeMediaSettings(import_checkpoint_files=2, conversion_workers=2))
    folder = tmp_path / "sky"
    folder.mkdir()
    for i in range(count):
        fits.writeto(folder / f"p{i}.fit", np.full((3, 7), i, dtype=np.uint16), header=fits.Header({"OBJECT": "strip"}))
    query = MediaImportInput(media_type=kind, source=HostDirectorySource(kind="host_directory", directory=str(folder)))
    plan = preview(media, query)
    op = commit(media, plan.preview_id, "fast-import").operation_id
    return media, op, runner.jobs[op]


def test_import_without_content_digest_and_durable_manifest(make_media, tmp_path, monkeypatch):
    media, op, run = schedule(make_media, tmp_path)
    publish = publication.publish_asset_stage

    def verify(paths, stage, expected):
        with media.database.open_read_session() as db:
            items = list(db.scalars(select(MediaOperationItemRecord)))
            assert len(items) == len(expected) == 5
            assert all(
                i.operation_item_receipt
                == {"fingerprint": expected[i.media_operation_item_intent["stored_filename"]].encode_file_identity()}
                for i in items
            )
            assert all(
                set(i.media_operation_item_intent["source_fingerprint"]) == {"size_bytes", "modified_ns", "device", "inode"} for i in items
            )
            assert all(
                "source_sha256" not in i.media_operation_item_intent and "source_size_bytes" not in i.media_operation_item_intent
                for i in items
            )
            assert all("stage_key" not in i.media_operation_item_intent for i in items)
        return publish(paths, stage, expected)

    monkeypatch.setattr(publication, "publish_asset_stage", verify)
    with (
        patch("hashlib.file_digest") as digest,
        patch.object(media.database, "open_write_transaction", wraps=media.database.open_write_transaction) as writes,
    ):
        run(OperationControl(Event(), Event()))
        digest.assert_not_called()
        # 3 member checkpoints, up to 4 fixed transactions for preparation, registration and completion.
        assert writes.call_count <= 7
    assert import_receipt(media, op).status == "completed"
    with media.database.open_read_session() as db:
        for i, file in enumerate(db.scalars(select(ManagedFileRecord).order_by(ManagedFileRecord.managed_file_position))):
            path = media.files.resolve_asset_directory("sequence", "sky") / file.managed_file_stored_filename
            assert (
                file.managed_file_registered_fingerprint
                == identity.read_media_file_identity(path, is_single_link_required=True).encode_file_identity()
            )
            assert (
                file.managed_file_conversion["source_size_bytes"] == (tmp_path / "sky" / file.managed_file_original_filename).stat().st_size
            )
            assert "source_sha256" not in file.managed_file_conversion
            assert np.all(fits.getdata(path) == i)


def test_independent_image_batch_checks_each_read_once_and_batches_commits(make_media, tmp_path, monkeypatch):
    from astrophoto.storage.media import reading

    media, runner = make_media(RuntimeMediaSettings(import_checkpoint_files=4, conversion_workers=4))
    folder = tmp_path / "batch"
    folder.mkdir()
    for index in range(10):
        fits.writeto(folder / f"p{index:02d}.fit", np.full((3, 7), index, dtype=np.uint16), header=fits.Header({"OBJECT": "strip"}))
    request = MediaImportInput(media_type="image", source=HostDirectorySource(kind="host_directory", directory=str(folder)))
    plan = preview(media, request)
    operation_id = commit(media, plan.preview_id, "batched-images").operation_id
    admitted = []
    fingerprint = reading.read_source_fingerprint

    def record_read(path):
        admitted.append(path)
        return fingerprint(path)

    monkeypatch.setattr(reading, "read_source_fingerprint", record_read)
    with patch.object(media.database, "open_write_transaction", wraps=media.database.open_write_transaction) as writes:
        runner.jobs[operation_id](OperationControl(Event(), Event()))
    result = import_receipt(media, operation_id)
    assert result.status == "completed" and result.created_count == 10
    assert sorted(admitted) == sorted(folder.glob("*.fit"))
    assert writes.call_count <= 16


def test_sequence_rejects_inaccessible_second_parent(make_media, tmp_path, monkeypatch):
    from astrophoto.storage.media import reading

    media, runner = make_media(RuntimeMediaSettings())
    paths = [tmp_path / "a" / "p0.fit", tmp_path / "b" / "p1.fit"]
    for path in paths:
        path.parent.mkdir()
        fits.writeto(path, np.ones((3, 7), dtype=np.uint16), header=fits.Header({"OBJECT": "strip"}))
    request = MediaImportInput(media_type="sequence", source=HostPathsSource(kind="host_paths", paths=list(map(str, paths))))
    plan = preview(media, request)
    op = commit(media, plan.preview_id, "mixed-parents").operation_id
    check = reading.read_source_fingerprint

    def deny_second(path):
        if path.parent == paths[1].parent:
            raise PermissionError("Second parent inaccessible")
        return check(path)

    monkeypatch.setattr(reading, "read_source_fingerprint", deny_second)
    runner.jobs[op](OperationControl(Event(), Event()))
    result = import_receipt(media, op)
    assert result.status == "failed" and result.failed_count == 1
    assert result.remaining_count == result.created_count == 0
    assert not list(media.files.library_storage_root.rglob("*.fits"))


@pytest.mark.parametrize("failure", ["stage_identity", "publish_parent"])
def test_batch_preparation_failure_discards_all_owned_stages(make_media, tmp_path, monkeypatch, failure):
    from astrophoto.services.media.imports import publish

    media, op, run = schedule(make_media, tmp_path, "image", 2)
    staging_root = media.files.resolve_library_path("runtime", "staging", "operations", str(op))
    observed = []
    if failure == "stage_identity":
        set_item = publish._set_item

        def fail_identity(*args, **kwargs):
            if "asset_stage_identity" in kwargs.get("intent", {}):
                observed.append(len(list(staging_root.iterdir())))
                raise OSError("Cannot save directory identity")
            return set_item(*args, **kwargs)

        monkeypatch.setattr(publish, "_set_item", fail_identity)
    else:
        parent = media.files.resolve_asset_directory("image", "p0").parent
        ensure = type(media.files).ensure_media_directory

        def deny_parent(files, path):
            if path == parent:
                observed.append(len(list(staging_root.rglob("*.fits"))))
                raise PermissionError("Cannot prepare destination")
            ensure(files, path)

        monkeypatch.setattr(type(media.files), "ensure_media_directory", deny_parent)
    run(OperationControl(Event(), Event()))
    result = import_receipt(media, op)
    assert observed == [2]
    assert result.status == "failed" and result.failed_count == 2
    assert not result.cleanup_pending and not result.created_count
    assert not staging_root.exists()
    assert len(list((tmp_path / "sky").glob("*.fit"))) == 2


def test_source_replaced_after_preview_is_rejected_before_conversion(make_media, tmp_path):
    media, op, run = schedule(make_media, tmp_path, count=1)
    source = tmp_path / "sky" / "p0.fit"
    before = source.stat()
    replacement = tmp_path / "replacement.fit"
    fits.writeto(replacement, np.ones((3, 7), dtype=np.uint16), header=fits.Header({"OBJECT": "strip"}))
    os.utime(replacement, ns=(before.st_atime_ns, before.st_mtime_ns))
    replacement.replace(source)
    after = source.stat()
    assert (after.st_size, after.st_mtime_ns) == (before.st_size, before.st_mtime_ns)
    assert after.st_ino != before.st_ino
    with patch("astrophoto.services.media.decoding.convert_to_fits") as convert:
        run(OperationControl(Event(), Event()))
        convert.assert_not_called()
    assert import_receipt(media, op).status == "failed"
    assert not media.files.resolve_asset_directory("sequence", "sky").exists()


@pytest.mark.parametrize("after_move", [False, True])
def test_replacement_blocks_registration_and_remains_in_place(make_media, tmp_path, monkeypatch, after_move):
    media, op, run = schedule(make_media, tmp_path, count=2)
    replacement = tmp_path / "replacement"
    replacement.write_bytes(b"belongs to user")
    if after_move:
        original = directories.rename_without_replacement

        def move(src, dst):
            original(src, dst)
            if replacement.exists():
                replacement.replace(dst / "p0.fits")

        monkeypatch.setattr(directories, "rename_without_replacement", move)
    else:
        original = publication.publish_asset_stage

        def swap(paths, stage, expected):
            replacement.replace(paths.resolve_asset_stage_path(stage.directory_stage_key) / "p0.fits")
            return original(paths, stage, expected)

        monkeypatch.setattr(publication, "publish_asset_stage", swap)
    run(OperationControl(Event(), Event()))
    result = import_receipt(media, op)
    assert result.status == "failed" and result.cleanup_pending
    with media.database.open_read_session() as db:
        assert db.scalar(select(ManagedFileRecord)) is None
    directory = media.files.resolve_asset_directory("sequence", "sky")
    assert directory.exists() is after_move
    retained = directory / "p0.fits" if after_move else next(media.files.library_storage_root.rglob("p0.fits"))
    assert retained.read_bytes() == b"belongs to user"


def test_retry_preview_cannot_be_committed_as_a_new_import(make_media, tmp_path):
    media, op, run = schedule(make_media, tmp_path, "image", 1)
    with patch.object(publication, "publish_asset_stage", side_effect=OSError("publication failed")):
        run(OperationControl(Event(), Event()))
    request = MediaImportInput(
        media_type="image",
        source=HostDirectorySource(kind="host_directory", directory=str(tmp_path / "sky")),
        retry_for={"operation_id": op, "unit_index": 0},
    )
    plan = preview(media, request)
    assert plan.allowed
    with pytest.raises(AstroPhotoError) as exc:
        commit(media, plan.preview_id, "ordinary-commit")
    assert exc.value.code == ApplicationErrorCode.INVALID_REQUEST
    assert exc.value.details["reason"] == "retry_plan_requires_retry"


def test_recovery_of_committed_members_without_final_receipt(make_media, tmp_path, monkeypatch):
    from importlib import import_module

    module = import_module("astrophoto.services.media.imports.commit")
    media, op, run = schedule(make_media, tmp_path, "image", 2)
    monkeypatch.setattr(module, "_finish_operation", lambda *a, **kw: None)
    run(OperationControl(Event(), Event()))
    _recover_import_operation(media, op)
    result = import_receipt(media, op)
    assert result.status == "completed" and result.created_count == 2
    assert len(list(media.files.library_storage_root.rglob("*.fits"))) == 2


def test_interruption_after_directory_rename_reconciles_from_checkpoints(make_media, tmp_path, monkeypatch):
    media, op, run = schedule(make_media, tmp_path)
    original = publication.publish_asset_stage

    def interrupt(*args):
        original(*args)
        raise KeyboardInterrupt

    monkeypatch.setattr(publication, "publish_asset_stage", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run(OperationControl(Event(), Event()))
    _recover_import_operation(media, op)
    assert not media.files.resolve_asset_directory("sequence", "sky").exists()
    assert import_receipt(media, op).created_count == 0


def test_truncated_image_is_discarded_before_publication(make_media, tmp_path, monkeypatch):
    media, op, run = schedule(make_media, tmp_path, count=1)
    write = staging.write_image_payload
    monkeypatch.setattr(
        staging,
        "write_image_payload",
        lambda paths, key, payload, **kwargs: write(paths, key, payload[:-1], **kwargs),
    )
    run(OperationControl(Event(), Event()))
    result = import_receipt(media, op)
    assert result.status == "failed" and not result.cleanup_pending
    assert not list(media.files.library_storage_root.rglob("*.fits"))


def test_write_failure_drains_siblings_and_discards_only_owned_files(make_media, tmp_path, monkeypatch):
    media, op, run = schedule(make_media, tmp_path)
    original = staging.os.fsync

    def fail(fd):
        if staging.os.fstat(fd).st_size == 5760:
            raise OSError("FITS flush failed")
        original(fd)

    monkeypatch.setattr(staging.os, "fsync", fail)
    run(OperationControl(Event(), Event()))
    result = import_receipt(media, op)
    assert result.status == "failed" and not result.cleanup_pending
    assert not list(media.files.library_storage_root.rglob("*.fits"))
    assert len(list((tmp_path / "sky").glob("*.fit"))) == 5
