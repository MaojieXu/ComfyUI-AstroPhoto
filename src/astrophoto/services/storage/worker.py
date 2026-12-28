"""Stage authorized files in a child process without opening a database or a host."""

import sys
from contextlib import ExitStack
from dataclasses import asdict
from functools import partial
from pathlib import Path
from threading import Event

from ...core.config.system import RuntimeMediaSettings
from ...core.resource_lifecycle import ResourceObserverCallback, bind_resource_observer, open_resource_allocation
from ...storage.library.layout import LibraryStorageLayout
from ...storage.media import ManagedMediaPaths, MediaDirectoryIdentity, MediaFileIdentity
from ...storage.media.identity import assert_directory_identity, delete_owned_file
from ...storage.media.staging import copy_registered_file
from ...storage.workers.pool import read_worker_message, write_worker_message
from ..media.decoding import MediaDecodeError, MediaProbeFactsRecord, MediaProbeResult
from ..media.imports.models import _ImportEntrySnapshot
from ..media.imports.prepare import write_import_stage
from ..media.runner import MediaOperationControlState
from .capacity import is_volume_full


def _request_worker_grant(worker_request_id: str, resource_grant_kind: str, requested_byte_count: int) -> None:
    """Wait for this request's authorization before allocating or writing.

    Args:
        worker_request_id: Unique parent-issued request identifier.
        resource_grant_kind: Memory or disk budget shared across children.
        requested_byte_count: Decoded size or actual encoded length.
    """
    write_worker_message(sys.stdout.buffer, {"id": worker_request_id, "kind":"grant", "grant": resource_grant_kind, "bytes": requested_byte_count})
    if read_worker_message(sys.stdin.buffer) != {"id": worker_request_id, "approved": True}:
        raise BrokenPipeError("Missing worker grant")


def _stage_import_request(worker_request_id: str, worker_request_payload: dict) -> dict:
    """Convert a single file and return only registration metadata and physical evidence.

    Args:
        worker_request_id: Message identifier used to obtain resource grants.
        worker_request_payload: Authorized source, destination and conversion parameters.
    """
    storage_root_path = Path(worker_request_payload["root"])
    assert_directory_identity(storage_root_path, MediaDirectoryIdentity.decode_directory_identity(worker_request_payload["root_identity"]))
    stage_parent_identity = worker_request_payload["stage_parent"]
    source_probe_fields = worker_request_payload["probe"]
    if source_probe_fields["media_probe_facts"]:
        source_probe_fields["media_probe_facts"] = MediaProbeFactsRecord(**source_probe_fields["media_probe_facts"])
    selected_import_entry = _ImportEntrySnapshot(
        input_source_index=worker_request_payload["item"],
        plan_item_index=worker_request_payload["item"],
        import_unit_index=worker_request_payload["unit"],
        source_file_path=Path(worker_request_payload["source"]),
        source_file_name=worker_request_payload["filename"],
        browser_upload_id=None,
        source_file_fingerprint=MediaFileIdentity.decode_file_identity(worker_request_payload["fingerprint"]),
        media_probe_result=MediaProbeResult(**source_probe_fields),
        target_asset_name=None,
        stored_file_name=None,
    )
    staged_media_file, registered_media_facts, conversion_metadata_record = write_import_stage(
        ManagedMediaPaths(LibraryStorageLayout(storage_root_path)),
        selected_import_entry,
        worker_request_payload["stage_key"],
        MediaOperationControlState(Event(), Event()),
        MediaDirectoryIdentity.decode_directory_identity(stage_parent_identity) if stage_parent_identity else None,
        RuntimeMediaSettings.model_validate(worker_request_payload["settings"]),
        write_admission_callback=partial(_request_worker_grant, worker_request_id, "write"),
        memory_admission_callback=partial(_request_worker_grant, worker_request_id, "memory"),
    )
    return {
        "fingerprint": staged_media_file.staged_file_identity.encode_file_identity(),
        "facts": asdict(registered_media_facts),
        "conversion": conversion_metadata_record,
    }


def _stage_archive_frame(worker_request_id: str, worker_request_payload: dict) -> dict:
    """Read one original frame, encode Pco once, then compare the staged pixels byte for byte.

    Args:
        worker_request_id: Private worker conversation.
        worker_request_payload: Physical source, reserved staging key and machine codec settings.
    """
    import numpy

    from ...core.config.system import RuntimeZarrSettings
    from ...storage.matrices import inspect_image_array, read_image_array
    from ...storage.media.identity import assert_file_identity, delete_owned_file
    from ...storage.media.staging import write_image_directory

    source_frame_path = Path(worker_request_payload["source"])
    target_frame_path = Path(worker_request_payload["destination"])
    original_file_identity = MediaFileIdentity.decode_file_identity(worker_request_payload["fingerprint"])
    source_image_array = inspect_image_array(source_frame_path, original_file_identity)
    _request_worker_grant(worker_request_id, "memory", int(source_image_array.nbytes))
    with ExitStack() as archive_frame_resources:
        original_frame_pixels = source_image_array[:]
        archive_frame_resources.enter_context(open_resource_allocation("memory", original_frame_pixels.nbytes))
        assert_file_identity(source_frame_path, original_file_identity)
        archived_file_identity = write_image_directory(
            target_frame_path,
            numpy.moveaxis(original_frame_pixels, -1, 0),
            None,
            MediaDirectoryIdentity.decode_directory_identity(worker_request_payload["parent"]),
            RuntimeZarrSettings.model_validate(worker_request_payload["settings"]),
            partial(_request_worker_grant, worker_request_id, "write"),
            is_archive_frame=True,
        )
        try:
            archived_frame_pixels = read_image_array(target_frame_path, archived_file_identity)
            archive_frame_resources.enter_context(open_resource_allocation("memory", archived_frame_pixels.nbytes))
            if (
                archived_frame_pixels.dtype != original_frame_pixels.dtype
                or archived_frame_pixels.shape != original_frame_pixels.shape
                or not numpy.array_equal(archived_frame_pixels.view(numpy.uint8), original_frame_pixels.view(numpy.uint8))
            ):
                raise ValueError("Lossless verification failed")
        except BaseException:
            delete_owned_file(target_frame_path, archived_file_identity)
            raise
        return {"fingerprint": archived_file_identity.encode_file_identity()}


def _build_worker_observer(worker_request_id: str) -> ResourceObserverCallback:
    """Keep allocation identities local to a single pipe request.

    Args:
        worker_request_id: Parent correlation key.
    """
    worker_allocation_sequence = 0

    def report_worker_allocation(lifecycle_action_name: str, runtime_resource_attributes: dict) -> int:
        """Send scalar allocation boundaries to the parent.

        Args:
            lifecycle_action_name: Local mapping or allocation change.
            runtime_resource_attributes: Logical size and category.
        """
        nonlocal worker_allocation_sequence
        if lifecycle_action_name in ("acquire","return"):
            return 0
        worker_allocation_sequence += 1
        worker_allocation_id = runtime_resource_attributes.get("resource_id",worker_allocation_sequence)
        write_worker_message(sys.stdout.buffer,{"id":worker_request_id,"kind":"resource","allocation_id":worker_allocation_id,
                                                "action":lifecycle_action_name,**runtime_resource_attributes})
        return worker_allocation_id
    return report_worker_allocation


def run_storage_worker() -> None:
    """Handle only known local operations and exit when the owning pipe closes."""
    while True:
        try:
            worker_request_envelope = read_worker_message(sys.stdin.buffer)
        except BrokenPipeError:
            return
        worker_request_id = worker_request_envelope["id"]
        worker_request_payload = worker_request_envelope["request"]
        packed_display_pixels = None
        try:
            with bind_resource_observer(_build_worker_observer(worker_request_id)):
                if worker_request_payload["action"] == "copy":
                    copied_file_identity = copy_registered_file(
                        Path(worker_request_payload["source"]),
                        Path(worker_request_payload["destination"]),
                        MediaFileIdentity.decode_file_identity(worker_request_payload["fingerprint"]),
                        MediaDirectoryIdentity.decode_directory_identity(worker_request_payload["parent"]),
                        partial(_request_worker_grant, worker_request_id, "write"),
                    )
                    if worker_request_payload.get("verify") and copied_file_identity.image_part_identities:
                        try:
                            from ...storage.matrices import inspect_image_array

                            copied_image_array = inspect_image_array(Path(worker_request_payload["destination"]), copied_file_identity)
                            _request_worker_grant(worker_request_id, "memory", int(copied_image_array.nbytes))
                            copied_image_array[:]
                        except Exception as verification_failure_error:
                            try:
                                delete_owned_file(Path(worker_request_payload["destination"]), copied_file_identity)
                            except (OSError, ValueError) as cleanup_failure_error:
                                verification_failure_error.add_note(
                                    f"Copy cleanup failed: {type(cleanup_failure_error).__name__}"
                                )
                            raise
                    worker_reply_payload = {"fingerprint": copied_file_identity.encode_file_identity()}
                elif worker_request_payload["action"] in ("decode_source","asset_display","render_region"):
                    from ..nodes.worker import run_pixel_request

                    worker_reply_payload, packed_display_pixels = run_pixel_request(worker_request_payload)
                elif worker_request_payload["action"] == "archive":
                    worker_reply_payload = _stage_archive_frame(worker_request_id, worker_request_payload)
                elif worker_request_payload["action"] == "import":
                    worker_reply_payload = _stage_import_request(worker_request_id, worker_request_payload)
                else:
                    raise ValueError("Unknown worker action")
        except MediaDecodeError as media_decode_error:
            worker_reply_payload = {"error": "decode", "reason": media_decode_error.media_error_code}
        except Exception as worker_execution_error:
            worker_reply_payload = {
                "error": "full" if is_volume_full(worker_execution_error) else "failed",
                "reason": type(worker_execution_error).__name__,
            }
        write_worker_message(sys.stdout.buffer, {"id": worker_request_id, "kind":"error" if "error" in worker_reply_payload else "result", **worker_reply_payload})
        if packed_display_pixels is not None:
            remaining_display_pixels = memoryview(packed_display_pixels).cast("B")
            while remaining_display_pixels:
                written_byte_count = sys.stdout.buffer.write(remaining_display_pixels)
                if not written_byte_count:
                    raise BrokenPipeError("Incomplete display response")
                remaining_display_pixels = remaining_display_pixels[written_byte_count:]
            sys.stdout.buffer.flush()
            del remaining_display_pixels, packed_display_pixels


if __name__ == "__main__":
    run_storage_worker()
