"""Verify bounded browser upload staging and expired-file cleanup."""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from astrophoto.storage.media import MediaFileIdentity, reading, uploads


def test_upload_paths_are_uuid_scoped_and_release_only_owned_regular_files(managed_media_paths):

    browser_upload_id = str(uuid4())
    upload_file_path = uploads.resolve_upload_path(managed_media_paths, browser_upload_id)
    assert upload_file_path.parent.name == "uploads"
    upload_file_path.write_bytes(b"upload")
    uploads.release_uploaded_file(
        managed_media_paths,
        browser_upload_id,
        reading.read_source_fingerprint(upload_file_path),
    )
    assert not upload_file_path.exists()
    with pytest.raises(ValueError):
        uploads.resolve_upload_path(managed_media_paths, "../outside")


def test_upload_writer_streams_and_verifies_content(managed_media_paths):

    browser_upload_id = str(uuid4())
    upload_file_writer = uploads.create_upload_writer(
        managed_media_paths,
        browser_upload_id,
        maximum_upload_bytes=100,
    )
    upload_file_writer.write_upload_chunk(b"fits-")
    upload_file_writer.write_upload_chunk(b"upload")
    uploaded_media_file = upload_file_writer.finish_upload_file()
    assert uploaded_media_file.browser_upload_id == browser_upload_id
    assert uploaded_media_file.uploaded_size_bytes == len(b"fits-upload")
    uploaded_file_identity = MediaFileIdentity.decode_file_identity(uploaded_media_file.uploaded_file_fingerprint)
    assert uploaded_file_identity == reading.read_source_fingerprint(uploads.resolve_upload_path(managed_media_paths, browser_upload_id))
    upload_file_path = uploads.resolve_upload_path(managed_media_paths, browser_upload_id)
    assert upload_file_path.read_bytes() == b"fits-upload"
    replacement_file_path = upload_file_path.with_suffix(".new")
    replacement_file_path.write_bytes(b"fits-upload")
    replacement_file_path.replace(upload_file_path)
    with pytest.raises(ValueError, match="identity changed"):
        uploads.release_uploaded_file(
            managed_media_paths,
            browser_upload_id,
            uploaded_file_identity,
        )
    assert upload_file_path.exists()


def test_upload_over_budget_and_cancellation_removes_partial_upload(managed_media_paths):

    browser_upload_id = str(uuid4())
    upload_file_writer = uploads.create_upload_writer(
        managed_media_paths,
        browser_upload_id,
        maximum_upload_bytes=2,
    )
    upload_file_writer.write_upload_chunk(b"ok")
    with pytest.raises(ValueError, match="budget"):
        upload_file_writer.write_upload_chunk(b"!")
    upload_file_writer.cancel_upload_write()
    assert not uploads.resolve_upload_path(managed_media_paths, browser_upload_id).exists()


def test_remove_expired_uploads_only_removes_old_canonical_regular_files(managed_media_paths):

    expiration_cutoff_time = datetime.now(UTC)
    expired_upload_id = str(uuid4())
    active_upload_id = str(uuid4())
    expired_upload_path = uploads.resolve_upload_path(managed_media_paths, expired_upload_id)
    active_upload_path = uploads.resolve_upload_path(managed_media_paths, active_upload_id)
    expired_upload_path.write_bytes(b"expired")
    active_upload_path.write_bytes(b"active")
    os.utime(
        expired_upload_path,
        ns=(int((expiration_cutoff_time - timedelta(seconds=5)).timestamp() * 1e9),) * 2,
    )
    os.utime(
        active_upload_path,
        ns=(int((expiration_cutoff_time + timedelta(seconds=5)).timestamp() * 1e9),) * 2,
    )
    malformed_upload_path = expired_upload_path.parent / (str(uuid4()).upper() + ".upload")
    malformed_upload_path.write_bytes(b"keep")
    unrelated_entry_path = expired_upload_path.parent / "notes.tmp"
    unrelated_entry_path.write_bytes(b"keep")

    assert uploads.remove_expired_uploads(
        managed_media_paths,
        expiration_cutoff_time=expiration_cutoff_time,
    ) == (1, len(b"expired"))
    assert not expired_upload_path.exists()
    assert active_upload_path.read_bytes() == b"active"
    assert malformed_upload_path.read_bytes() == b"keep"
    assert unrelated_entry_path.read_bytes() == b"keep"


def test_remove_expired_uploads_requires_aware_cutoff(managed_media_paths):

    with pytest.raises(ValueError, match="timezone-aware"):
        uploads.remove_expired_uploads(
            managed_media_paths,
            expiration_cutoff_time=datetime.now(),
        )
