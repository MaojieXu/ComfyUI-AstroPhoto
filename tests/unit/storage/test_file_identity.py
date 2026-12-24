"""Keep durable identity fields independent of Python attribute names."""

import pytest

from astrophoto.storage.media.identity import MediaDirectoryIdentity, MediaFileIdentity


def test_media_identity_preserves_receipt_fields():
    stored_identity_fields = {"size_bytes": 513, "modified_ns": 1700100000000000001, "device": 123, "inode": 456}

    restored_file_identity = MediaFileIdentity.decode_file_identity(stored_identity_fields)

    assert restored_file_identity == MediaFileIdentity(513, 1700100000000000001, 123, 456)
    assert restored_file_identity.encode_file_identity() == stored_identity_fields
    assert MediaDirectoryIdentity.decode_directory_identity({"device": 123, "inode": 456}) == MediaDirectoryIdentity(123, 456)


@pytest.mark.parametrize(
    "invalid_receipt_fields", [{"device": 1}, {"device": 1, "inode": 2, "size_bytes": 3, "modified_ns": 4, "unknown": 5}]
)
def test_file_identity_rejects_incomplete_or_extended_receipts(invalid_receipt_fields):
    with pytest.raises(TypeError):
        MediaFileIdentity.decode_file_identity(invalid_receipt_fields)
