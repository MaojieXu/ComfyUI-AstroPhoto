"""Regression coverage for source identity replacement at import open boundaries."""

from contextlib import contextmanager
from pathlib import Path
from threading import Event

import numpy
from PIL import Image

from astrophoto.schemas.media import HostPathsSource, MediaImportInput
from astrophoto.services.media.imports.commit import commit_import_plan
from astrophoto.services.media.imports.preview import build_import_preview
from astrophoto.services.media.receipts import read_import_receipt
from astrophoto.services.media.runner import MediaOperationControlState


def test_import_rejects_raster_open_identity_swap(media_runtime_factory, tmp_path, monkeypatch):
    """Reject a source restored to its original path after the decoder opened a replacement."""
    # Arrange: keep the replacement bytes reachable only through the stream opened during the swap.
    library_media_runtime, media_operation_runner = media_runtime_factory()
    source_media_path = tmp_path / "capture.bmp"
    replacement_media_path = tmp_path / "replacement.bmp"
    source_backup_path = tmp_path / "capture.backup"
    expected_image_pixels = numpy.full((4, 5, 3), 11, dtype=numpy.uint8)
    replacement_image_pixels = numpy.full((4, 5, 3), 99, dtype=numpy.uint8)
    Image.fromarray(expected_image_pixels).save(source_media_path)
    Image.fromarray(replacement_image_pixels).save(replacement_media_path)
    import_plan_snapshot = build_import_preview(
        library_media_runtime,
        MediaImportInput(
            media_type="image",
            source=HostPathsSource(kind="host_paths", paths=[str(source_media_path)]),
        ),
    )
    assert (
        import_plan_snapshot.is_import_allowed
        and import_plan_snapshot.import_plan_item_records[0].planned_action_kind == "to_fits"
    )
    accepted_operation_receipt = commit_import_plan(
        library_media_runtime, import_plan_snapshot.import_preview_identifier, "identity-swap"
    )
    original_path_open = Path.open
    has_source_swap_occurred = False

    def open_replaced_source_path(opened_source_path, *open_positional_arguments, **open_keyword_arguments):
        """Swap the source during Path.open and restore its original path after use.

        Args:
            opened_source_path: Path object on which the monkeypatched open was invoked.
            *open_positional_arguments: Positional arguments forwarded to the wrapped path open.
            **open_keyword_arguments: Keyword arguments forwarded to the wrapped path open.
        """
        nonlocal has_source_swap_occurred
        if has_source_swap_occurred or opened_source_path != source_media_path:
            return original_path_open(opened_source_path, *open_positional_arguments, **open_keyword_arguments)
        has_source_swap_occurred = True
        opened_source_path.replace(source_backup_path)
        replacement_media_path.replace(opened_source_path)
        try:
            opened_source_stream = original_path_open(opened_source_path, *open_positional_arguments, **open_keyword_arguments)
        except BaseException:
            opened_source_path.replace(replacement_media_path)
            source_backup_path.replace(opened_source_path)
            raise

        @contextmanager
        def restore_source_after_close():
            """Close the opened replacement stream and restore the original source path."""
            try:
                yield opened_source_stream
            finally:
                opened_source_stream.close()
                opened_source_path.replace(replacement_media_path)
                source_backup_path.replace(opened_source_path)

        return restore_source_after_close()

    monkeypatch.setattr(Path, "open", open_replaced_source_path)
    # Act: run the admission-bound converter while the opened path and its final path disagree.
    media_operation_runner.media_jobs_by_id[accepted_operation_receipt.media_operation_identifier](
        MediaOperationControlState(Event(), Event())
    )
    media_operation_receipt = read_import_receipt(
        library_media_runtime, accepted_operation_receipt.media_operation_identifier
    )

    # Assert: the original pixels are restored and the unverified conversion never commits.
    assert has_source_swap_occurred
    with original_path_open(source_media_path, "rb") as source_image_stream:
        with Image.open(source_image_stream) as restored_source_image:
            numpy.testing.assert_array_equal(numpy.asarray(restored_source_image), expected_image_pixels)
    assert media_operation_receipt.operation_status_kind == "failed"
    assert media_operation_receipt.created_asset_count == 0
