"""Prepare one file without confusing the source bytes with a converted product."""

import hashlib
import uuid

from ....core.error_catalog import ErrorCode
from ....core.errors import AstroPhotoError
from ....storage.media import reading, staging, uploads
from .. import decoding
from ..runtime import MediaRuntime
from .models import _Entry


def prepare_file(runtime: MediaRuntime, entry: _Entry, stage_key: str):
    expected = entry.fingerprint
    if expected is None or reading.source_fingerprint(entry.path) != expected:
        raise ValueError("Source changed after preview")
    if entry.probe.action == "to_fits":
        with reading.open_source(entry.path, expected) as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if entry.expected_sha256 and digest != entry.expected_sha256:
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "retry_content_mismatch"})
        temp_id = str(uuid.uuid4())
        temp_path = uploads.upload_path(runtime.files, temp_id)
        try:
            converted = decoding.convert_to_fits(entry.path, temp_path, max_decoded_bytes=runtime.settings.max_decoded_bytes)
            staged = staging.stage_copy(runtime.files, temp_path, stage_key=stage_key, max_bytes=runtime.settings.max_upload_bytes)
        finally:
            uploads.release_upload(runtime.files, temp_id)
        facts = converted.facts
        conversion = dict(converted.conversion)
    elif entry.probe.action == "copy":
        staged = staging.stage_copy(runtime.files, entry.path, stage_key=stage_key, max_bytes=runtime.settings.max_upload_bytes)
        digest = staged.sha256
        facts = entry.probe.facts
        conversion = {"source_format": entry.probe.source_format, "conversion_method": "copy"}
    else:
        raise ValueError("Cannot publish a blocked source")
    try:
        if entry.expected_sha256 and digest != entry.expected_sha256:
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "retry_content_mismatch"})
        if reading.source_fingerprint(entry.path) != expected:
            raise ValueError("Source changed during import")
    except Exception:
        staging.discard_staged(runtime.files, staged)
        raise
    conversion.update(source_sha256=digest, source_size_bytes=expected.size_bytes)
    return staged, facts, conversion
