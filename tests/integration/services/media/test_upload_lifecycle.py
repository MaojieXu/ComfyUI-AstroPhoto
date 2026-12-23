from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import uuid4

import pytest
from sqlalchemy import event

from astrophoto.core.errors import AstroPhotoError
from astrophoto.schemas.media import MediaImportInput, UploadSource, UploadSourceItem
from astrophoto.services.media.imports.commit import commit
from astrophoto.services.media.imports.preview import preview, revoke_plan
from astrophoto.services.media.imports.uploads import _cleanup_expired_uploads, begin_upload, finish_upload, release_uploads
from astrophoto.services.media.receipts import import_receipt, lookup_operation, operation_detail
from astrophoto.services.media.recovery.startup import recover_startup
from astrophoto.services.media.runner import OperationControl
from astrophoto.storage.media import uploads as media_uploads


def uploaded(service, count):
    items = []
    for index in range(count):
        uid = str(uuid4())
        writer = begin_upload(service, uid)
        writer.write(b"FITS-CONTENT")
        finish_upload(service, writer)
        items.append(UploadSourceItem(upload_id=uid, name=f"Light_{index}.fit"))
    return MediaImportInput(media_type="image", source=UploadSource(kind="uploads", items=items))


def test_demo_upload_is_session_scoped_and_regular_upload_stays_durable(make_media, monkeypatch):
    service, _ = make_media()
    service.image_demo = True
    with monkeypatch.context() as patch:
        syncs = []
        patch.setattr(media_uploads.os, "fsync", syncs.append)
        data = uploaded(service, 1)
        assert not syncs
        service.image_demo = False
        uploaded(service, 1)
        assert len(syncs) == 1
    restarted, _ = make_media()
    restarted.image_demo = True
    assert media_uploads.upload_path(restarted.files, data.source.items[0].upload_id).exists()
    with pytest.raises(AstroPhotoError) as error:
        preview(restarted, data)
    assert error.value.details["reason"] == "upload_expired_or_unavailable"


@pytest.mark.parametrize("count", [1, 8])
def test_completed_upload_release_queries(make_media, database, monkeypatch, count, fits_probe):
    service, runner = make_media()
    data = uploaded(service, count)
    plan = preview(service, data)
    accepted = commit(service, plan.preview_id, "upload-series")
    op = accepted.operation_id
    assert operation_detail(service, op, caller_scope="workbench").cancellable
    assert not operation_detail(service, op, caller_scope="agent").cancellable
    with pytest.raises(AstroPhotoError):
        revoke_plan(service, plan.preview_id, caller_scope="workbench")
    statements = []

    def observe(conn, cursor, statement, parameters, context, executemany):
        if "asset_operation" in statement and statement.startswith("SELECT"):
            statements.append(statement)

    from astrophoto.services.media.imports import commit as commit_module

    release = commit_module._release_operation_uploads

    def measured(runtime, operation_id, upload_ids):
        event.listen(database._reader, "before_cursor_execute", observe)
        try:
            release(runtime, operation_id, upload_ids)
        finally:
            event.remove(database._reader, "before_cursor_execute", observe)

    monkeypatch.setattr(commit_module, "_release_operation_uploads", measured)
    runner.jobs[op](OperationControl(Event(), Event()))
    assert len(statements) == 1
    assert import_receipt(service, op).created_count == count
    assert not service._uploads
    assert plan.preview_id not in service._plans
    assert commit(service, plan.preview_id, "upload-series").operation_id == op
    result = lookup_operation(service, "import", "upload-series", caller_scope="workbench")
    assert "request_metadata" not in result.result


def test_cancel_previews_preserves_shared_upload(make_media, tmp_path, fits_probe):
    service, _ = make_media()
    data = uploaded(service, 1)
    uid = data.source.items[0].upload_id
    first = preview(service, data)
    second = preview(service, data)
    with pytest.raises(AstroPhotoError):
        revoke_plan(service, first.preview_id, caller_scope="agent")
    revoke_plan(service, first.preview_id, caller_scope="workbench")
    with pytest.raises(AstroPhotoError):
        commit(service, first.preview_id, "revoked")
    release_uploads(service, {uid}, caller_scope="workbench")
    assert uid in service._uploads
    revoke_plan(service, second.preview_id, caller_scope="workbench")
    release_uploads(service, {uid}, caller_scope="workbench")
    assert not list(tmp_path.rglob("*.upload"))


def test_batch_release_checks_owners_before_cleanup_and_reads_protection_once(make_media, database, tmp_path):
    service, _ = make_media()
    data = uploaded(service, 8)
    ids = {item.upload_id for item in data.source.items}
    with pytest.raises(AstroPhotoError):
        release_uploads(service, ids, caller_scope="agent")
    assert set(service._uploads) == ids
    reads = []

    def observe(connection):
        reads.append(connection)

    event.listen(database._reader, "begin", observe)
    try:
        release_uploads(service, set(sorted(ids)[:4]), caller_scope="workbench")
        assert len(reads) == 1 and len(service._uploads) == 4
        _cleanup_expired_uploads(service, datetime.now(UTC) + timedelta(days=1))
        assert len(reads) == 2 and not service._uploads
    finally:
        event.remove(database._reader, "begin", observe)
    assert not list(tmp_path.rglob("*.upload"))


def test_startup_recovery_uses_the_ttl_expired_upload_cutoff(make_media, monkeypatch):
    service, _runner = make_media()
    observed = []

    def cleanup_expired_uploads(_files, *, older_than):
        observed.append(older_than)
        return 0, 0

    monkeypatch.setattr(media_uploads, "cleanup_expired_uploads", cleanup_expired_uploads)
    recover_startup(service)

    assert observed
    assert observed[0] <= datetime.now(UTC) - timedelta(seconds=service.settings.preview_ttl_seconds - 1)
