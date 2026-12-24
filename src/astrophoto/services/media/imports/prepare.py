"""Bounded in-memory conversion. Only the coordinator touches durable state."""

import shutil
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from typing import BinaryIO

from ....core.config.system import RuntimeMediaSettings
from ....storage.media import MediaDirectoryIdentity, reading, staging
from ....storage.media.identity import verify_source_after_read
from .. import decoding
from ..decoding.video import convert_to_ser
from ..operations import _OperationCancelled
from ..runner import OperationControl
from ..runtime import MediaRuntime
from .models import _Entry

type Converted = tuple[decoding.ConversionResult, bytes]
type TakeConversion = Callable[[_Entry], Converted]


def _convert(settings: RuntimeMediaSettings, entry: _Entry, control: OperationControl) -> Converted:
    if control.stopping:
        raise _OperationCancelled
    fingerprint = reading.read_source_fingerprint(entry.path)
    if fingerprint != entry.fingerprint:
        raise ValueError("Source changed after preview")
    result = decoding.convert_to_fits(entry.path, facts=entry.probe.facts, max_decoded_bytes=settings.max_decoded_bytes)
    verify_source_after_read(entry.path, fingerprint)
    return result


def conversion_slots(settings: RuntimeMediaSettings, images) -> int:
    largest = max((e.probe.estimated_decoded_bytes or 0 for e in images), default=0)
    return min(
        len(images),
        max(1, settings.conversion_workers // settings.max_workers),
        max(1, settings.import_pixel_budget_bytes // max(1, largest)),
    )


@contextmanager
def conversion_window(
    runtime: MediaRuntime,
    entries: tuple[_Entry, ...],
    control: OperationControl,
    *,
    settings: RuntimeMediaSettings | None = None,
) -> Iterator[TakeConversion]:
    """Only prefetch separate images or append frames. New sequences schedule whole writes."""
    images = [entry for entry in entries if entry.probe.action == "to_fits"]
    settings = settings or runtime.settings
    slots = conversion_slots(settings, images)
    if slots < 2:
        yield lambda entry: _convert(settings, entry, control)
        return
    pool = ThreadPoolExecutor(max_workers=slots, thread_name_prefix="astrophoto-fits")
    pending: dict[int, Future[Converted]] = {}
    indices = {item.item_index: i for i, item in enumerate(images)}
    cursor = 0

    def take(entry: _Entry) -> Converted:
        nonlocal cursor
        if control.stopping:
            raise _OperationCancelled
        # A failed image can leave the unit before take() is called.
        position = indices[entry.item_index]
        for key in list(pending):
            if indices[key] < position:
                pending.pop(key).cancel()
        cursor = max(cursor, position)
        while len(pending) < slots and cursor < len(images) and not control.stopping:
            item = images[cursor]
            cursor += 1
            pending[item.item_index] = pool.submit(_convert, settings, item, control)
        if control.stopping:
            raise _OperationCancelled
        return pending.pop(entry.item_index).result()

    try:
        yield take
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
        pending.clear()


def prepare_file(
    runtime: MediaRuntime,
    entry: _Entry,
    stage_key: str,
    take: TakeConversion,
    control: OperationControl,
    *,
    stage_identity: MediaDirectoryIdentity | None = None,
):
    expected = entry.fingerprint
    if expected is None:
        raise ValueError("Missing source identity")
    if entry.probe.action == "to_npy":
        from ..decoding.matrix import write_matrix

        if not runtime.image_demo or not entry.probe.estimated_output_bytes:
            raise ValueError("Unexpected matrix import")

        def write_image(output: BinaryIO):
            nonlocal facts
            if control.stopping:
                raise _OperationCancelled
            if reading.read_source_fingerprint(entry.path) != expected:
                raise ValueError("Source changed after preview")
            facts = write_matrix(entry.path, entry.probe, output)
            verify_source_after_read(entry.path, expected)
            if control.stopping:
                raise _OperationCancelled

        staged = staging.write_staged_file(
            runtime.files,
            stage_key,
            write_image,
            stage_budget_bytes=entry.probe.estimated_output_bytes,
            stage_directory_identity=stage_identity,
        )
        conversion = {"source_format": "fits", "conversion_method": "to_npy"}
    elif entry.probe.action == "to_fits":
        converted, payload = take(entry)
        if control.stopping:
            raise _OperationCancelled

        staged = staging.write_image_payload(runtime.files, stage_key, payload, stage_directory_identity=stage_identity)
        facts = converted.facts
        conversion = dict(converted.conversion)
    elif entry.probe.action == "to_ser":

        def check():
            if control.stopping:
                raise _OperationCancelled

        def write_video(output: BinaryIO):
            nonlocal converted
            with reading.open_verified_source(entry.path, expected) as source:
                converted = convert_to_ser(source, output, size=expected.media_size_bytes, probe=entry.probe, check=check)

        staged = staging.write_staged_file(
            runtime.files,
            stage_key,
            write_video,
            stage_budget_bytes=shutil.disk_usage(runtime.files.library_storage_root).free,
            stage_directory_identity=stage_identity,
        )
        facts = converted.facts
        conversion = dict(converted.conversion)
    elif entry.probe.action == "copy":
        staged = staging.stage_source_copy(
            runtime.files,
            entry.path,
            operation_stage_key=stage_key,
            stage_budget_bytes=expected.media_size_bytes if entry.probe.can_copy_fits else runtime.settings.max_upload_bytes,
            expected_source_identity=expected,
            stage_directory_identity=stage_identity,
        )
        facts = entry.probe.facts
        conversion = {"source_format": entry.probe.source_format, "conversion_method": "copy"}
    else:
        raise ValueError("Cannot publish a blocked source")
    try:
        expected_size = expected.media_size_bytes if entry.probe.action == "copy" else facts.size_bytes
        if staged.media_size_bytes != expected_size:
            raise ValueError("Unexpected staged file size")
        if entry.probe.action == "to_ser" and reading.read_source_fingerprint(entry.path) != expected:
            raise ValueError("Source changed during import")
    except Exception:
        staging.remove_staged_file(runtime.files, staged)
        raise
    conversion["source_size_bytes"] = expected.media_size_bytes
    return staged, facts, conversion
