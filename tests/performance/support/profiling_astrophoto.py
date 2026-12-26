"""AstroPhoto-specific instrumentation targets for profile and trace modes."""

from __future__ import annotations

import inspect
from contextlib import ExitStack
from typing import Any
from unittest.mock import patch

from astrophoto.core.filesystem import operations as measurement_core_files
from astrophoto.core.filesystem import paths as measurement_core_paths
from astrophoto.database.connection import schema as database_catalog_schema
from astrophoto.database.connection import transactions as database_transaction_module
from astrophoto.services.assets import preview as measurement_asset_preview
from astrophoto.services.assets import service as measurement_asset_service
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.media import decoding, receipts
from astrophoto.services.media import operations as measurement_media_operations
from astrophoto.services.media import preview as measurement_media_preview
from astrophoto.services.media import repair as measurement_media_repair
from astrophoto.services.media.decoding import fits as measurement_fits_codec
from astrophoto.services.media.decoding import raster as measurement_raster_codec
from astrophoto.services.media.decoding import video as measurement_video_codec
from astrophoto.services.media.exports import export as measurement_media_export
from astrophoto.services.media.imports import append as measurement_import_append
from astrophoto.services.media.imports import commit as measurement_import_commit
from astrophoto.services.media.imports import generated as measurement_import_generated
from astrophoto.services.media.imports import prepare as measurement_import_prepare
from astrophoto.services.media.imports import preview as measurement_import_preview
from astrophoto.services.media.imports import publish as measurement_import_publish
from astrophoto.services.media.imports import retry as measurement_import_retry
from astrophoto.storage.media import deletions as measurement_storage_deletions
from astrophoto.storage.media import directories, identity, paths, publication, reading, staging
from astrophoto.storage.media import uploads as measurement_uploads_module


class ProfiledDescriptorAdapter:
    """Represent one profiled descriptor adapter.
    """
    def __init__(self, declared_init_original: Any, benchmark_profiler_instance: Any, descriptive_name_text: str) -> None:
        """Initialize a descriptor proxy that records access spans.

        Args:
            declared_init_original: Original descriptor whose access methods are proxied.
            benchmark_profiler_instance: Profiler recording descriptor access spans.
            descriptive_name_text: Stable span name recorded for descriptor access.
        """
        self._original_data_descriptor = declared_init_original
        self._active_profile_recorder = benchmark_profiler_instance
        self._attribute_descriptor_name = descriptive_name_text

    def __get__(self, declared_instance_record: Any, resource_owner_record: Any = None) -> Any:
        """Return the descriptor value while recording its access span.

        Args:
            declared_instance_record: Instance receiving the descriptor access.
            resource_owner_record: Owner class passed through the descriptor protocol.
        """
        if declared_instance_record is None:
            return self
        with self._active_profile_recorder.record_profile_span(
            self._attribute_descriptor_name, declared_span_category="media"
        ):
            return self._original_data_descriptor.__get__(declared_instance_record, resource_owner_record)

    def __set__(self, declared_instance_record: Any, recorded_measurement_value: Any) -> None:
        """Assign through the original descriptor and its optional setter.

        Args:
            declared_instance_record: Instance receiving the attribute assignment.
            recorded_measurement_value: Value assigned to the descriptor attribute.
        """
        attribute_setter_callable = getattr(self._original_data_descriptor, "__set__", None)
        if attribute_setter_callable is None:
            raise AttributeError(f"Attribute {self._attribute_descriptor_name} is read-only")
        attribute_setter_callable(declared_instance_record, recorded_measurement_value)

    def __delete__(self, declared_instance_record: Any) -> None:
        """Delete the descriptor value through its optional deleter.

        Args:
            declared_instance_record: Instance receiving the attribute deletion.
        """
        attribute_deleter_callable = getattr(self._original_data_descriptor, "__delete__", None)
        if attribute_deleter_callable is None:
            raise AttributeError(f"Attribute {self._attribute_descriptor_name} cannot be deleted")
        attribute_deleter_callable(declared_instance_record)


class RawPyImageAdapter:
    """Represent one raw py image adapter.
    """
    def __init__(self, declared_init_raw: Any, benchmark_profiler_instance: Any) -> None:
        """Initialize a rawpy proxy that records decoder access spans.

        Args:
            declared_init_raw: Decoded rawpy image context manager to proxy.
            benchmark_profiler_instance: Profiler recording decoder access spans.
        """
        self._raw_py_handle = declared_init_raw
        self._active_profile_recorder = benchmark_profiler_instance

    def __enter__(self) -> RawPyImageAdapter:
        """Record the decoder's context entry and retain the proxied decoder."""
        self._raw_py_handle.__enter__()
        return self

    def __exit__(self, exit_exception_type: Any, handled_exception_value: Any, declared_exit_traceback: Any) -> Any:
        """Exit the proxied rawpy context with the original exception details.

        Args:
            exit_exception_type: Exception type supplied by the context protocol.
            handled_exception_value: Exception instance when the block raised.
            declared_exit_traceback: Traceback supplied for the raised exception.
        """
        return self._raw_py_handle.__exit__(exit_exception_type, handled_exception_value, declared_exit_traceback)

    @property
    def raw_image_visible(self) -> Any:
        """Raw image visible.
        """
        with self._active_profile_recorder.record_profile_span(
            "media.raw_image_visible", declared_span_category="media"
        ):
            return self._raw_py_handle.raw_image_visible

    def __getattr__(self, descriptive_name_text: str) -> Any:
        """Forward an attribute lookup to the wrapped rawpy handle.

        Args:
            descriptive_name_text: Attribute name requested from the proxy.
        """
        return getattr(self._raw_py_handle, descriptive_name_text)


def measure_file_byte_count(
    recorded_measurement_value: publication.PublishedMediaFile
    | staging.StagedMediaFile
    | reading.ExportedMediaFile
    | measurement_uploads_module.UploadedMediaFile,
    recorded_profile_span: Any,
) -> None:
    """Record the observed file byte count on one finished span.

    Args:
        recorded_measurement_value: Staged, published, exported or uploaded file whose byte count is reported.
        recorded_profile_span: Span receiving the logical byte count attribute.
    """
    if isinstance(recorded_measurement_value, publication.PublishedMediaFile):
        observed_file_bytes = recorded_measurement_value.published_file_identity.media_size_bytes
    elif isinstance(recorded_measurement_value, staging.StagedMediaFile):
        observed_file_bytes = recorded_measurement_value.staged_file_identity.media_size_bytes
    elif isinstance(recorded_measurement_value, measurement_uploads_module.UploadedMediaFile):
        observed_file_bytes = recorded_measurement_value.uploaded_file_identity.media_size_bytes
    else:
        observed_file_bytes = recorded_measurement_value.exported_file_identity.media_size_bytes
    if isinstance(observed_file_bytes, int):
        recorded_profile_span.span_attribute_mapping["logical_bytes"] = observed_file_bytes


def collect_identity_file_operations(benchmark_profiler_instance: Any, file_operations_stack: ExitStack) -> None:
    """Install reversible probes around storage identity operations.

    Args:
        benchmark_profiler_instance: Profiler installing the operation probes.
        file_operations_stack: Exit stack owning reversible attribute patches.
    """
    for descriptive_name_text, file_operation_callback in (
        ("file_identity", identity.read_media_file_identity),
        ("regular_file", identity.read_regular_file_stat),
        ("directory_identity", identity.read_media_directory_identity),
        ("list_directory_entries", identity.list_directory_entries),
        ("verify_manifest", identity.verify_directory_manifest),
        ("move_owned_file", identity.move_owned_file),
        ("assert_identity", identity.assert_file_identity),
        ("written_identity", identity.verify_written_file),
        ("unlink_owned_file", identity.delete_owned_file),
        ("remove_partial", identity.remove_partial_file),
    ):
        benchmark_profiler_instance.install_callable_patch(
            file_operations_stack,
            file_operation_callback,
            f"file.{descriptive_name_text}",
            patch_callable_category="file",
        )
    for descriptive_name_text, file_operation_callback in (("write_bytes_atomic", measurement_core_files.write_atomic_bytes),):
        benchmark_profiler_instance.install_callable_patch(file_operations_stack, file_operation_callback, f"file.{descriptive_name_text}", patch_callable_category="file")
    benchmark_profiler_instance.install_callable_patch(file_operations_stack, measurement_core_paths.resolve_checked_path, "file.checked_path", patch_callable_category="file")
    benchmark_profiler_instance.install_callable_patch(file_operations_stack, paths.validate_media_directory, "file.check_directory", patch_callable_category="file")
    benchmark_profiler_instance.install_attribute_patch(
        file_operations_stack,
        paths.ManagedMediaPaths,
        "ensure_media_directory",
        "file.ensure_directory",
        patch_attribute_category="file",
    )


def collect_storage_file_operations(benchmark_profiler_instance: Any, file_operations_stack: ExitStack) -> None:
    """Install reversible probes around managed-media storage operations.

    Args:
        benchmark_profiler_instance: Profiler installing the operation probes.
        file_operations_stack: Exit stack owning reversible attribute patches.
    """
    benchmark_profiler_instance.install_callable_patch(
        file_operations_stack,
        directories.rename_directory_verified,
        "file.rename_directory_verified",
        patch_callable_category="file",
        patch_callable_static_attributes={"stage": "final"},
    )
    benchmark_profiler_instance.install_callable_patch(
        file_operations_stack,
        directories.rename_asset_directory,
        "file.rename_asset_directory",
        patch_callable_category="file",
        patch_callable_static_attributes={"stage": "final"},
    )
    for descriptive_name_text, file_operation_callback, workflow_stage_name, file_result_callback in (
        ("write_stage", staging.write_staged_file, "staging", measure_file_byte_count),
        ("write_image_payload", staging.write_image_payload, "staging", measure_file_byte_count),
        ("stage_copy", staging.stage_source_copy, "staging", measure_file_byte_count),
        ("discard_staged", staging.remove_staged_file, "cleanup", None),
    ):
        benchmark_profiler_instance.install_callable_patch(
            file_operations_stack,
            file_operation_callback,
            f"file.{descriptive_name_text}",
            patch_callable_category="file",
            patch_callable_static_attributes={"stage": workflow_stage_name},
            patch_callable_after_callback=file_result_callback,
        )
    benchmark_profiler_instance.install_attribute_patch(
        file_operations_stack,
        staging._StageBudgetWriter,
        "write",
        "file.stream_write",
        patch_attribute_category="file",
        patch_attribute_static_attributes={"stage": "staging", "operation": "write"},
        patch_attribute_attributes_callback=lambda parsed_argument_values, file_operations_kwargs: {"logical_bytes": len(parsed_argument_values[1]) if len(parsed_argument_values) > 1 else None},
    )
    for descriptive_name_text, file_operation_callback, workflow_stage_name, file_result_callback, is_file_context_manager in (
        ("source_fingerprint", reading.read_source_fingerprint, "source", None, False),
        ("open_source", reading.open_verified_source, "source", None, True),
        ("inspect", reading.read_managed_file_identity, None, None, False),
        ("list_asset_entries", reading.list_asset_entries, None, None, False),
        ("copy_out", reading.copy_managed_file, "export", measure_file_byte_count, False),
        ("verify_export_directory", reading.verify_export_directory, "export", None, False),
        ("open_read", reading.open_managed_file, None, None, True),
    ):
        benchmark_profiler_instance.install_callable_patch(
            file_operations_stack,
            file_operation_callback,
            f"file.{descriptive_name_text}",
            patch_callable_category="file",
            is_patch_callable_contextmanager=is_file_context_manager,
            patch_callable_static_attributes={"stage": workflow_stage_name} if workflow_stage_name else None,
            patch_callable_after_callback=file_result_callback,
        )
    benchmark_profiler_instance.install_callable_patch(
        file_operations_stack,
        reading.read_authorized_source_identity,
        "file.source_fingerprint",
        patch_callable_category="file",
        patch_callable_static_attributes={"stage": "source"},
    )
    for descriptive_name_text, file_operation_callback, workflow_stage_name, file_result_callback in (
        ("create_asset_stage", publication.create_asset_stage, "staging", None),
        ("publish_asset_stage", publication.publish_asset_stage, "final", None),
        ("publish", publication.publish_staged_file, "final", measure_file_byte_count),
        ("discard_asset_stage", publication.remove_asset_stage, "cleanup", None),
    ):
        benchmark_profiler_instance.install_callable_patch(
            file_operations_stack,
            file_operation_callback,
            f"file.{descriptive_name_text}",
            patch_callable_category="file",
            patch_callable_static_attributes={"stage": workflow_stage_name},
            patch_callable_after_callback=file_result_callback,
        )
    for descriptive_name_text, file_operation_callback, workflow_stage_name in (
        ("stage_asset_removal", measurement_storage_deletions.stage_asset_removal, "cleanup"),
        ("purge_asset_removal", measurement_storage_deletions.remove_staged_asset, "cleanup"),
        ("restore_asset_removal", measurement_storage_deletions.restore_asset_removal, "cleanup"),
    ):
        benchmark_profiler_instance.install_callable_patch(
            file_operations_stack,
            file_operation_callback,
            f"file.{descriptive_name_text}",
            patch_callable_category="file",
            patch_callable_static_attributes={"stage": workflow_stage_name},
        )
    benchmark_profiler_instance.install_callable_patch(
        file_operations_stack,
        measurement_uploads_module.create_upload_writer,
        "file.begin_upload",
        patch_callable_category="file",
        patch_callable_static_attributes={"stage": "upload"},
    )
    benchmark_profiler_instance.install_callable_patch(
        file_operations_stack,
        measurement_uploads_module.release_uploaded_file,
        "file.release_upload",
        patch_callable_category="file",
        patch_callable_static_attributes={"stage": "cleanup"},
    )
    benchmark_profiler_instance.install_callable_patch(
        file_operations_stack,
        measurement_uploads_module.remove_expired_uploads,
        "file.cleanup_expired_uploads",
        patch_callable_category="file",
        patch_callable_static_attributes={"stage": "cleanup"},
    )
    benchmark_profiler_instance.install_attribute_patch(
        file_operations_stack,
        measurement_uploads_module.BoundedUploadWriter,
        "write_upload_chunk",
        "file.upload.write",
        patch_attribute_category="file",
        patch_attribute_static_attributes={"stage": "upload", "operation": "write"},
        patch_attribute_attributes_callback=lambda parsed_argument_values, file_operations_kwargs: {"logical_bytes": len(parsed_argument_values[1]) if len(parsed_argument_values) > 1 else None},
    )
    benchmark_profiler_instance.install_attribute_patch(
        file_operations_stack,
        measurement_uploads_module.BoundedUploadWriter,
        "finish_upload_file",
        "file.upload.finish",
        patch_attribute_category="file",
        patch_attribute_static_attributes={"stage": "upload"},
        patch_attribute_after_callback=measure_file_byte_count,
    )
    benchmark_profiler_instance.install_attribute_patch(
        file_operations_stack,
        measurement_uploads_module.BoundedUploadWriter,
        "cancel_upload_write",
        "file.upload.abort",
        patch_attribute_category="file",
        patch_attribute_static_attributes={"stage": "cleanup"},
    )


def collect_decoder_boundaries(benchmark_profiler_instance: Any, decoder_boundaries_stack: ExitStack) -> None:
    """Instrument the media decoders for the duration of this measurement.

    Args:
        benchmark_profiler_instance: Profiler installing decoder boundary probes.
        decoder_boundaries_stack: Exit stack owning reversible decoder patches.
    """
    import rawpy
    import tifffile
    from astropy.io import fits as measurement_astropy_fits
    from PIL import Image

    benchmark_profiler_instance.install_attribute_patch(decoder_boundaries_stack, Image, "open", "media.pillow_open", patch_attribute_category="media")
    benchmark_profiler_instance.install_attribute_patch(decoder_boundaries_stack, Image.Image, "load", "media.pillow_load", patch_attribute_category="media")
    benchmark_profiler_instance.install_attribute_patch(decoder_boundaries_stack, Image.Image, "tobytes", "media.pillow_tobytes", patch_attribute_category="media")
    benchmark_profiler_instance.install_attribute_patch(decoder_boundaries_stack, Image.Image, "convert", "media.pillow_convert", patch_attribute_category="media")
    benchmark_profiler_instance.install_attribute_patch(decoder_boundaries_stack, tifffile.TiffPage, "asarray", "media.tifffile_asarray", patch_attribute_category="media")
    decoder_boundaries_open_raw = benchmark_profiler_instance.wrap_callable_function(rawpy.imread, "media.rawpy_open", declared_wrap_category="media")
    decoder_boundaries_stack.enter_context(patch.object(rawpy, "imread", lambda *parsed_argument_values, **decoder_boundaries_kwargs: RawPyImageAdapter(decoder_boundaries_open_raw(*parsed_argument_values, **decoder_boundaries_kwargs), benchmark_profiler_instance)))
    for fits_hdu_class in (measurement_astropy_fits.PrimaryHDU, measurement_astropy_fits.ImageHDU):
        decoder_boundaries_stack.enter_context(patch.object(fits_hdu_class, "data", ProfiledDescriptorAdapter(fits_hdu_class.data, benchmark_profiler_instance, "media.astropy_hdu_data")))
    try:
        import imagecodecs
    except ImportError:
        return
    for descriptive_name_text in ("png_decode", "apng_decode"):
        if hasattr(imagecodecs, descriptive_name_text):
            benchmark_profiler_instance.install_attribute_patch(decoder_boundaries_stack, imagecodecs, descriptive_name_text, f"media.imagecodecs_{descriptive_name_text}", patch_attribute_category="media")


def collect_media_workflow_probes(benchmark_profiler_instance: Any, media_workflow_stack: ExitStack) -> None:
    """Collect media workflow probes.

    Args:
        benchmark_profiler_instance: Profiler installing media workflow probes.
        media_workflow_stack: Exit stack owning reversible media workflow patches.
    """
    benchmark_profiler_instance.install_attribute_patch(
        media_workflow_stack,
        database_transaction_module.DatabaseTransactionManager,
        "open_read_session",
        "db.transaction.read",
        patch_attribute_category="db",
        is_patch_attribute_contextmanager=True,
    )
    benchmark_profiler_instance.install_attribute_patch(
        media_workflow_stack,
        database_transaction_module.DatabaseTransactionManager,
        "open_write_transaction",
        "db.transaction.write",
        patch_attribute_category="db",
        is_patch_attribute_contextmanager=True,
    )
    benchmark_profiler_instance.install_attribute_patch(
        media_workflow_stack, database_transaction_module.DatabaseTransactionManager, "_publish_committed_changes", "db.publish_changes", patch_attribute_category="db"
    )
    benchmark_profiler_instance.install_attribute_patch(media_workflow_stack, database_transaction_module, "_commit_write_transaction", "db.commit", patch_attribute_category="db")
    benchmark_profiler_instance.install_attribute_patch(media_workflow_stack, database_transaction_module, "verify_database_identity", "db.identity_verify", patch_attribute_category="db")
    benchmark_profiler_instance.install_callable_patch(
        media_workflow_stack,
        database_catalog_schema.verify_database_identity,
        "db.identity_verify",
        patch_callable_category="db",
    )
    benchmark_profiler_instance.install_callable_patch(
        media_workflow_stack,
        measurement_import_preview.build_import_preview,
        "workflow.import.preview",
        patch_callable_category="workflow",
        patch_callable_after_callback=lambda import_preview_plan, recorded_profile_span: recorded_profile_span.span_attribute_mapping.update(
            {
                "allowed": getattr(import_preview_plan, "is_import_allowed", None),
                "items": getattr(import_preview_plan, "total_item_count", None),
                "planned_assets": getattr(import_preview_plan, "planned_asset_count", None),
            }
        ),
    )
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_import_commit.commit_import_plan, "workflow.import.commit", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_import_commit._run_import_operation, "workflow.import.execute", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_import_generated.stage_import_members, "workflow.import.stage_members", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_import_publish._publish_import_unit, "workflow.import.publish_unit", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(
        media_workflow_stack,
        measurement_import_publish._publish_image_batch,
        "workflow.import.publish_image_batch",
        patch_callable_category="workflow",
    )
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_import_prepare.prepare_import_file, "workflow.import.prepare_file", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_import_prepare._convert_import_source, "media.convert", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(
        media_workflow_stack,
        measurement_import_prepare.open_conversion_window,
        "workflow.import.conversion_window",
        patch_callable_category="workflow",
        is_patch_callable_contextmanager=True,
    )
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_import_append._append_sequence_unit, "workflow.import.append_unit", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_import_retry.retry_import_operation, "workflow.import.retry", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_media_operations.cancel_media_operation, "workflow.operation.cancel", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_media_export.schedule_asset_export, "workflow.export", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_media_repair.restore_managed_media_file, "workflow.repair", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_media_repair._run_repair_operation, "workflow.repair.execute", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, receipts.read_import_receipt, "workflow.import.receipt", patch_callable_category="workflow")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, decoding.convert_to_fits, "media.convert_to_fits", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_fits_codec._build_native_pixels, "media.native_pixels", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, decoding.fits.read_media_pixels, "media.read_pixels", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, decoding.probe_media_input, "media.probe", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_raster_codec.read_raster_pixels, "media.read_raster", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_video_codec.convert_to_ser, "media.convert_to_ser", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_video_codec._decode_video_frames, "media.video_frames", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_video_codec.stream_ser_frame_views, "media.ser_frames", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_video_codec.write_ser_stream, "media.write_ser", patch_callable_category="media")
    benchmark_profiler_instance.install_callable_patch(media_workflow_stack, measurement_media_preview.render_asset_preview, "media.render_preview", patch_callable_category="media")
    benchmark_profiler_instance.install_attribute_patch(
        media_workflow_stack,
        measurement_fits_codec.numpy,
        "ascontiguousarray",
        "media.ascontiguousarray",
        patch_attribute_category="media",
    )
    collect_decoder_boundaries(benchmark_profiler_instance, media_workflow_stack)
    try:
        import fitsio
        import fitsio.hdu.image as measurement_fitsio_image
    except ImportError:
        return
    benchmark_profiler_instance.install_attribute_patch(media_workflow_stack, fitsio.FITS, "create_image_hdu", "media.fits_create_hdu", patch_attribute_category="media")
    benchmark_profiler_instance.install_attribute_patch(media_workflow_stack, fitsio.FITS, "read_raw", "media.fits_read_raw", patch_attribute_category="media")
    benchmark_profiler_instance.install_attribute_patch(media_workflow_stack, measurement_fitsio_image.ImageHDU, "delete_keys", "media.fits_delete_comments", patch_attribute_category="media")
    benchmark_profiler_instance.install_attribute_patch(
        media_workflow_stack,
        measurement_fitsio_image.ImageHDU,
        "write",
        "media.fits_write_hdu",
        patch_attribute_category="media",
    )
    benchmark_profiler_instance.install_attribute_patch(media_workflow_stack, fitsio.FITS, "write", "media.fits_encode", patch_attribute_category="media")


def collect_entrypoint_probes(benchmark_profiler_instance: Any, declared_entrypoints_stack: ExitStack) -> None:
    """Collect entrypoint probes.

    Args:
        benchmark_profiler_instance: Profiler installing API and MCP entry probes.
        declared_entrypoints_stack: Exit stack owning reversible entrypoint patches.
    """
    from astrophoto.api import request as measurement_api_request
    from astrophoto.api import response as measurement_api_response
    from astrophoto.api.middleware import security as measurement_api_security
    from astrophoto.mcp import discovery as measurement_mcp_discovery
    from astrophoto.mcp import entrypoints
    from astrophoto.services.media.recovery import startup as measurement_recovery_startup

    benchmark_profiler_instance.install_callable_patch(
        declared_entrypoints_stack,
        measurement_api_security.check_http_request_access,
        "http.authorize",
        patch_callable_category="http",
    )
    benchmark_profiler_instance.install_callable_patch(declared_entrypoints_stack, measurement_api_request.read_json_body, "http.body", patch_callable_category="http")
    benchmark_profiler_instance.install_attribute_patch(
        declared_entrypoints_stack,
        measurement_api_request.HttpRequestData,
        "parse_request_input",
        "http.parse",
        patch_attribute_category="http",
    )
    benchmark_profiler_instance.install_callable_patch(
        declared_entrypoints_stack,
        measurement_api_response.encode_json_result,
        "http.encode",
        patch_callable_category="http",
    )
    benchmark_profiler_instance.install_attribute_patch(declared_entrypoints_stack, entrypoints.PublicToolEntry, "run", "mcp.entry.run", patch_attribute_category="mcp")
    for descriptive_name_text in ("list_available_categories", "describe_category_operations", "invoke_declared_operation"):
        benchmark_profiler_instance.install_attribute_patch(
            declared_entrypoints_stack,
            measurement_mcp_discovery.PublicOperationCatalog,
            descriptive_name_text,
            f"mcp.catalog.{descriptive_name_text}",
            patch_attribute_category="mcp",
        )
    benchmark_profiler_instance.install_callable_patch(
        declared_entrypoints_stack,
        measurement_recovery_startup.recover_startup_operations,
        "workflow.recovery.startup",
        patch_callable_category="workflow",
    )


def install_astrophoto_instrumentation(
    benchmark_profiler_instance: Any,
    instrument_astrophoto_stack: ExitStack,
    *,
    should_instrument_services: bool,
) -> None:
    """Install all AstroPhoto instrumentation targets for one profiler.

    Args:
        benchmark_profiler_instance: Profiler receiving spans and trace events.
        instrument_astrophoto_stack: Exit stack owning reversible patch contexts.
        should_instrument_services: Whether service methods are also instrumented.
    """
    collect_identity_file_operations(benchmark_profiler_instance, instrument_astrophoto_stack)
    collect_storage_file_operations(benchmark_profiler_instance, instrument_astrophoto_stack)
    collect_media_workflow_probes(benchmark_profiler_instance, instrument_astrophoto_stack)
    collect_entrypoint_probes(benchmark_profiler_instance, instrument_astrophoto_stack)
    if should_instrument_services:
        for instrument_astrophoto_class in (
            EquipmentProfileService,
            EquipmentSetupService,
            measurement_asset_service.AssetLibraryService,
            measurement_asset_preview.AssetPreviewService,
        ):
            instrument_astrophoto_module_name = instrument_astrophoto_class.__module__.split("astrophoto.")[-1]
            for descriptive_name_text, _instrument_astrophoto_member in inspect.getmembers(
                instrument_astrophoto_class, inspect.isfunction
            ):
                if descriptive_name_text.startswith("_"):
                    continue
                benchmark_profiler_instance.install_attribute_patch(
                    instrument_astrophoto_stack,
                    instrument_astrophoto_class,
                    descriptive_name_text,
                    f"service.{instrument_astrophoto_module_name.rsplit('.', 1)[-1]}.{descriptive_name_text}",
                    patch_attribute_category="service",
                )
