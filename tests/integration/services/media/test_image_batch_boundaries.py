"""Independent image import isolation, cancellation and recovery."""

import _winapi
from threading import Event

import numpy as np
import pytest
from astropy.io import fits
from sqlalchemy import select
from sqlalchemy.orm import Session

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.database.models import ManagedFileRecord, MediaAssetRecord, MediaOperationItemRecord
from astrophoto.schemas.media import MediaImportInput, RetryImportInput
from astrophoto.services.media.imports import commit, prepare, publish
from astrophoto.services.media.imports.preview import preview
from astrophoto.services.media.imports.retry import retry_import
from astrophoto.services.media.receipts import import_receipt
from astrophoto.services.media.recovery.startup import recover_startup
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import publication, staging


def schedule_images(make_media, tmp_path, names=("a", "b")):
    media, runner = make_media(RuntimeMediaSettings(import_checkpoint_files=2, conversion_workers=1))
    folder = tmp_path / "input"
    folder.mkdir()
    paths = []
    for index, name in enumerate(names):
        path = folder / f"{name}.fit"
        fits.writeto(path, np.full((3, 7), index, dtype=np.uint16), header=fits.Header({"OBJECT": "strip"}))
        paths.append(str(path))
    request = MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": paths})
    plan = preview(media, request)
    op = commit.commit(media, plan.preview_id, "image-batch").operation_id
    return media, runner, op


def registered(media):
    with media.database.open_read_session() as session:
        return list(
            session.scalars(select(MediaAssetRecord.media_asset_name).join(ManagedFileRecord).order_by(MediaAssetRecord.media_asset_id))
        )


def test_stage_redirect_during_conversion_never_writes_outside(make_media, tmp_path, monkeypatch):
    media, runner, op = schedule_images(make_media, tmp_path, ("a",))
    outside = tmp_path / "outside"
    outside.mkdir()
    convert = prepare.decoding.convert_to_fits
    links = []

    def redirect(*args, **kwargs):
        result = convert(*args, **kwargs)
        directory = next(media.files.resolve_library_path("runtime", "staging", "operations", str(op)).iterdir())
        directory.rename(tmp_path / "original")
        _winapi.CreateJunction(str(outside), str(directory))
        links.append(directory)
        return result

    monkeypatch.setattr(prepare.decoding, "convert_to_fits", redirect)
    try:
        runner.jobs[op](OperationControl(Event(), Event()))
        receipt = import_receipt(media, op)
        assert links and receipt.status == "failed" and receipt.cleanup_pending
        assert not list(outside.iterdir()) and not registered(media)
    finally:
        for link in links:
            link.rmdir()


def test_source_redirect_after_admission_rejects_same_file(make_media, tmp_path, monkeypatch):
    media, runner, op = schedule_images(make_media, tmp_path)
    original = prepare._convert
    folder = tmp_path / "input"
    moved = tmp_path / "moved"

    def redirect(settings, entry, control):
        if entry.path.stem == "b":
            folder.rename(moved)
            _winapi.CreateJunction(str(moved), str(folder))
        return original(settings, entry, control)

    monkeypatch.setattr(prepare, "_convert", redirect)
    try:
        runner.jobs[op](OperationControl(Event(), Event()))
        assert moved.exists() and registered(media) == ["a"]
        assert import_receipt(media, op).retryable_units == [1]
    finally:
        if folder.is_junction():
            folder.rmdir()


@pytest.mark.parametrize("moment", ["last_write", "first_publish", "registration"])
def test_cancel_preserves_previous_batch_only(make_media, tmp_path, monkeypatch, moment):
    media, runner, op = schedule_images(make_media, tmp_path, ("a", "b", "c", "d"))
    control = OperationControl(Event(), Event())
    module, name, at = {
        "last_write": (staging, "write_image_payload", 4),
        "first_publish": (publication, "publish_asset_stage", 3),
        "registration": (publish, "_register_asset", 3),
    }[moment]
    original = getattr(module, name)
    calls = 0

    def cancel(*args, **kwargs):
        nonlocal calls
        result = original(*args, **kwargs)
        calls += 1
        if calls == at:
            control.cancel_requested.set()
        return result

    monkeypatch.setattr(module, name, cancel)
    runner.jobs[op](control)
    receipt = import_receipt(media, op)
    assert receipt.status == "cancelled" and not receipt.cleanup_pending
    assert receipt.remaining == receipt.retryable_units == [2, 3]
    assert registered(media) == ["a", "b"]
    assert sorted(path.name for path in media.files.library_storage_root.rglob("*.fits")) == ["a.fits", "b.fits"]


def test_cancel_preserves_previous_conversion_error(make_media, tmp_path, monkeypatch):
    media, runner, op = schedule_images(make_media, tmp_path)
    control = OperationControl(Event(), Event())
    original = prepare._convert

    def fail_then_cancel(settings, entry, control):
        if entry.path.stem == "a":
            raise ValueError("Conversion failed")
        control.cancel_requested.set()
        return original(settings, entry, control)

    monkeypatch.setattr(prepare, "_convert", fail_then_cancel)
    runner.jobs[op](control)
    receipt = import_receipt(media, op)
    assert receipt.status == "cancelled" and receipt.remaining == [1]
    assert receipt.failed_count == 1 and receipt.failed[0].unit_index == 0
    assert receipt.failed[0].stage == "preparing" and receipt.retryable_units == [0, 1]


def test_names_use_database_normalization(make_media, tmp_path):
    media, runner, op = schedule_images(make_media, tmp_path, ("a", " a"))
    runner.jobs[op](OperationControl(Event(), Event()))
    assert import_receipt(media, op).created_count == 2
    assert registered(media) == ["a", "a (2)"]


def test_successful_batch_never_needs_a_savepoint(make_media, tmp_path, monkeypatch):
    media, runner, op = schedule_images(make_media, tmp_path)

    def unexpected(*args, **kwargs):
        pytest.fail("A successful batch used a savepoint")

    monkeypatch.setattr(Session, "begin_nested", unexpected)
    runner.jobs[op](OperationControl(Event(), Event()))
    assert registered(media) == ["a", "b"]


def test_unique_conflict_rolls_back_only_one_image(make_media, tmp_path, monkeypatch):
    media, runner, op = schedule_images(make_media, tmp_path)
    calls = []
    original = publication.publish_asset_stage

    def record_publish(*args, **kwargs):
        calls.append(args[1].media_asset_name)
        return original(*args, **kwargs)

    monkeypatch.setattr(publication, "publish_asset_stage", record_publish)
    monkeypatch.setattr(publish, "name_key", lambda name: "a")
    runner.jobs[op](OperationControl(Event(), Event()))
    receipt = import_receipt(media, op)
    assert receipt.status == "partial" and receipt.retryable_units == [1]
    assert calls == ["a", "b"]
    assert not receipt.cleanup_pending and registered(media) == ["a"]
    assert not media.files.resolve_asset_directory("image", "b").exists()


@pytest.mark.parametrize("bad", ["a", "b"])
def test_target_redirect_is_local_to_one_image(make_media, tmp_path, bad):
    media, runner, op = schedule_images(make_media, tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    target = media.files.resolve_asset_directory("image", bad)
    target.parent.mkdir(exist_ok=True, parents=True)
    _winapi.CreateJunction(str(outside), str(target))
    try:
        runner.jobs[op](OperationControl(Event(), Event()))
        receipt = import_receipt(media, op)
        assert receipt.status == "partial" and receipt.failed_count == 1
        assert registered(media) == (["b"] if bad == "a" else ["a"])
        assert target.is_junction() and not list(outside.iterdir())
    finally:
        target.rmdir()


def test_recovered_batch_can_reselect_and_retry_each_uncommitted_image(make_media, tmp_path, monkeypatch):
    media, runner, op = schedule_images(make_media, tmp_path, ("a", "b", "c", "d"))
    original = publication.publish_asset_stage

    def interrupt(files, stage, *args, **kwargs):
        result = original(files, stage, *args, **kwargs)
        if stage.media_asset_name == "c":
            raise KeyboardInterrupt
        return result

    with monkeypatch.context() as changes:
        changes.setattr(publication, "publish_asset_stage", interrupt)
        with pytest.raises(KeyboardInterrupt):
            runner.jobs[op](OperationControl(Event(), Event()))
    recover_startup(media)
    receipt = import_receipt(media, op)
    assert not receipt.cleanup_pending and receipt.remaining == receipt.retryable_units == [2, 3]
    assert registered(media) == ["a", "b"]
    for index, name in enumerate(("c", "d"), start=2):
        request = MediaImportInput(
            media_type="image",
            source={"kind": "host_paths", "paths": [str(tmp_path / "input" / f"{name}.fit")]},
            retry_for={"operation_id": op, "unit_index": index},
        )
        plan = preview(media, request)
        retry = RetryImportInput(unit_indices=[index], preview_id=plan.preview_id, idempotency_key=f"retry-{index}")
        assert retry_import(media, op, retry, caller_scope="workbench").operation_id == op
        runner.jobs[op](OperationControl(Event(), Event()))
    assert registered(media) == ["a", "b", "c", "d"]
    assert import_receipt(media, op).status == "completed"


def test_cancel_with_unrecorded_cleanup_is_recovered_on_startup(make_media, tmp_path, monkeypatch):
    media, runner, op = schedule_images(make_media, tmp_path)
    control = OperationControl(Event(), Event())
    original = publication.publish_asset_stage

    def cancel_after_publish(*args, **kwargs):
        result = original(*args, **kwargs)
        control.cancel_requested.set()
        return result

    def busy(*args, **kwargs):
        raise OSError("Cannot record cleanup")

    with monkeypatch.context() as changes:
        changes.setattr(publication, "publish_asset_stage", cancel_after_publish)
        changes.setattr(publish, "_update_item", busy)
        changes.setattr(publish, "_mark_cleanup_pending", busy)
        with pytest.raises(publish._BatchRecoveryRequired):
            runner.jobs[op](control)
    assert import_receipt(media, op).status == "running"
    assert media.files.resolve_asset_directory("image", "a").exists()
    recover_startup(media)
    receipt = import_receipt(media, op)
    assert not receipt.cleanup_pending and receipt.retryable_units == [0, 1]
    assert not list(media.files.library_storage_root.rglob("*.fits")) and not registered(media)


def test_stage_intents_are_durable_before_any_directory_is_created(make_media, tmp_path, monkeypatch):
    media, runner, op = schedule_images(make_media, tmp_path)
    with media.database.open_read_session() as session:
        items = list(session.scalars(select(MediaOperationItemRecord)))
        keys = {item.media_operation_item_intent["asset_stage_key"] for item in items}
        assert len(keys) == 2 and all(item.media_operation_item_stage == "queued" for item in items)
    assert all(not media.files.resolve_asset_stage_path(key).exists() for key in keys)
    create = publication.create_asset_stage

    def check(*args, **kwargs):
        keys.remove(kwargs["requested_stage_key"])
        return create(*args, **kwargs)

    monkeypatch.setattr(publication, "create_asset_stage", check)
    runner.jobs[op](OperationControl(Event(), Event()))
    assert not keys and import_receipt(media, op).created_count == 2


@pytest.mark.parametrize("copy", [True, False])
def test_parent_redirect_between_check_and_open_is_rejected(make_media, tmp_path, monkeypatch, copy):
    media, runner = make_media()
    folder = tmp_path / "source"
    folder.mkdir()
    source = folder / "a.fit"
    moved = tmp_path / "moved"
    header = None if copy else fits.Header({"OBJECT": "strip"})
    fits.writeto(source, np.ones((3, 7), dtype=np.uint16), header=header)
    request = MediaImportInput(media_type="image", source={"kind": "host_paths", "paths": [str(source)]})
    plan = preview(media, request)
    assert plan.items[0].action == ("copy" if copy else "to_fits")
    op = commit.commit(media, plan.preview_id, "redirect").operation_id
    module, name = (staging, "read_regular_file_stat") if copy else (prepare.reading, "read_source_fingerprint")
    original = getattr(module, name)

    def redirect(path, *args, **kwargs):
        result = original(path, *args, **kwargs)
        if path == source and not moved.exists():
            folder.rename(moved)
            _winapi.CreateJunction(str(moved), str(folder))
        return result

    monkeypatch.setattr(module, name, redirect)
    try:
        runner.jobs[op](OperationControl(Event(), Event()))
        assert moved.exists() and import_receipt(media, op).failed_count == 1
        assert not registered(media) and not list(media.files.library_storage_root.rglob("*.fits"))
    finally:
        if folder.is_junction():
            folder.rmdir()
