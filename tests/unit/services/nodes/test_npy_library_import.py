"""Verify a single published NPY result enters the existing image importer."""

from threading import Condition
from types import SimpleNamespace

import numpy

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.services.media.imports import prepare
from astrophoto.services.media.imports.models import _ImportEntrySnapshot
from astrophoto.services.nodes.resources import _build_workflow_snapshot
from astrophoto.storage.nodes.matrices import write_node_image_matrix


def test_workflow_npy_import_preserves_pixels_for_zarr_encoding(tmp_path, monkeypatch):
    source_image_pixels = numpy.array([[[-0.25, 0.5, 1.5], [0.1, 0.2, 0.3]]], dtype=numpy.float32)
    source_image_path = tmp_path / "result.npy"
    write_node_image_matrix(source_image_path, source_image_pixels)
    workflow_source_snapshot = _build_workflow_snapshot(source_image_path, "result.npy")
    assert workflow_source_snapshot.media_probe_result.import_media_action == "to_zarr"
    import_entry_snapshot = _ImportEntrySnapshot(
        0, 0, 0, source_image_path, "result.npy", None,
        workflow_source_snapshot.source_file_fingerprint, workflow_source_snapshot.media_probe_result,
        "Result", "result.zarr",
    )
    staged_image_pixels = []

    def capture_staged_image(managed_media_paths, operation_stage_key, decoded_image_pixels, **image_stage_options):
        """Observe the pixel planes handed to the existing encoder.

        Args:
            managed_media_paths: Storage owner supplied to the writer.
            operation_stage_key: Destination selected by the import coordinator.
            decoded_image_pixels: Channel-first samples selected for encoding.
            image_stage_options: Runtime and directory settings passed to the writer.
        """
        staged_image_pixels.append(decoded_image_pixels.copy())
        return SimpleNamespace(staged_file_identity=SimpleNamespace(media_size_bytes=123))

    monkeypatch.setattr(prepare.staging, "write_image_array", capture_staged_image)
    media_runtime_stub = SimpleNamespace(managed_media_paths=object(), media_runtime_settings=RuntimeMediaSettings())
    operation_control_stub = SimpleNamespace(image_budget_condition=Condition(), reserved_pixel_bytes=0, is_stop_requested=False)
    _, imported_media_facts, image_conversion_metadata = prepare.prepare_import_file(
        media_runtime_stub, import_entry_snapshot, "stage/result.zarr", operation_control_stub
    )
    numpy.testing.assert_array_equal(staged_image_pixels[0], numpy.moveaxis(source_image_pixels, -1, 0))
    assert imported_media_facts.media_file_format == "zarr"
    assert image_conversion_metadata["source_format"] == "npy"
    assert operation_control_stub.reserved_pixel_bytes == 0
