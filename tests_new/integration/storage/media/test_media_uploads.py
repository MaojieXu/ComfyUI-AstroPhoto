import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from astrophoto_new.storage.media import FileIdentity, reading, uploads


def test_upload_paths_are_uuid_scoped_and_release_only_owned_regular_files(media_files):
    upload_id = str(uuid4())
    path = uploads.upload_path(media_files, upload_id)
    assert path.parent.name == "uploads"
    path.write_bytes(b"upload")
    uploads.release_upload(media_files, upload_id, reading.source_fingerprint(path))
    assert not path.exists()
    with pytest.raises(ValueError):
        uploads.upload_path(media_files, "../outside")


def test_upload_writer_streams_and_verifies_content(media_files):
    upload_id = str(uuid4())
    writer = uploads.begin_upload(media_files, upload_id, max_bytes=100)
    writer.write(b"fits-")
    writer.write(b"upload")
    result = writer.finish()
    assert result.upload_id == upload_id
    assert result.size_bytes == len(b"fits-upload")
    identity = FileIdentity(**result.fingerprint)
    assert identity == reading.source_fingerprint(uploads.upload_path(media_files, upload_id))
    assert uploads.upload_path(media_files, upload_id).read_bytes() == b"fits-upload"
    path = uploads.upload_path(media_files, upload_id)
    replacement = path.with_suffix(".new")
    replacement.write_bytes(b"fits-upload")
    replacement.replace(path)
    with pytest.raises(ValueError, match="identity changed"):
        uploads.release_upload(media_files, upload_id, identity)
    assert path.exists()


def test_upload_over_budget_and_abort_removes_partial_upload(media_files):
    upload_id = str(uuid4())
    writer = uploads.begin_upload(media_files, upload_id, max_bytes=2)
    writer.write(b"ok")
    with pytest.raises(ValueError, match="budget"):
        writer.write(b"!")
    writer.abort()
    assert not uploads.upload_path(media_files, upload_id).exists()


def test_cleanup_expired_uploads_only_removes_old_canonical_regular_files(media_files):
    cutoff = datetime.now(UTC)
    expired_id, active_id = str(uuid4()), str(uuid4())
    expired = uploads.upload_path(media_files, expired_id)
    active = uploads.upload_path(media_files, active_id)
    expired.write_bytes(b"expired")
    active.write_bytes(b"active")
    os.utime(expired, ns=(int((cutoff - timedelta(seconds=5)).timestamp() * 1e9),) * 2)
    os.utime(active, ns=(int((cutoff + timedelta(seconds=5)).timestamp() * 1e9),) * 2)
    malformed = expired.parent / (str(uuid4()).upper() + ".upload")
    malformed.write_bytes(b"keep")
    unrelated = expired.parent / "notes.tmp"
    unrelated.write_bytes(b"keep")

    assert uploads.cleanup_expired_uploads(media_files, older_than=cutoff) == (1, len(b"expired"))
    assert not expired.exists()
    assert active.read_bytes() == b"active"
    assert malformed.read_bytes() == b"keep"
    assert unrelated.read_bytes() == b"keep"


def test_cleanup_expired_uploads_requires_aware_cutoff(media_files):
    with pytest.raises(ValueError, match="timezone-aware"):
        uploads.cleanup_expired_uploads(media_files, older_than=datetime.now())
