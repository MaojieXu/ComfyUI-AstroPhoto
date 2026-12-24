"""AstroPhoto-specific instrumentation targets for profile and trace modes."""

from __future__ import annotations

import inspect
from contextlib import ExitStack
from typing import Any
from unittest.mock import patch

from astrophoto.core.filesystem import operations as core_files
from astrophoto.core.filesystem import paths as core_paths
from astrophoto.database.connection import schema as database_catalog_schema
from astrophoto.database.connection import transactions as database_transaction_module
from astrophoto.services.assets import preview as asset_preview
from astrophoto.services.assets import service as asset_service
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.media import decoding, receipts
from astrophoto.services.media import operations as media_operations
from astrophoto.services.media import preview as media_preview
from astrophoto.services.media import repair as media_repair
from astrophoto.services.media.decoding import fits as fits_codec
from astrophoto.services.media.decoding import raster as raster_codec
from astrophoto.services.media.decoding import video as video_codec
from astrophoto.services.media.exports import export as media_export
from astrophoto.services.media.imports import append as import_append
from astrophoto.services.media.imports import commit as import_commit
from astrophoto.services.media.imports import generated as import_generated
from astrophoto.services.media.imports import prepare as import_prepare
from astrophoto.services.media.imports import preview as import_preview
from astrophoto.services.media.imports import publish as import_publish
from astrophoto.services.media.imports import retry as import_retry
from astrophoto.storage.media import deletions as storage_deletions
from astrophoto.storage.media import directories, identity, paths, publication, reading, staging
from astrophoto.storage.media import uploads as uploads_module


class _ProfiledDescriptor:
    def __init__(self, original: Any, profiler: Any, name: str) -> None:
        self._original = original
        self._profiler = profiler
        self._name = name

    def __get__(self, instance: Any, owner: Any = None) -> Any:
        if instance is None:
            return self
        with self._profiler.span(self._name, category="media"):
            return self._original.__get__(instance, owner)

    def __set__(self, instance: Any, value: Any) -> None:
        setter = getattr(self._original, "__set__", None)
        if setter is None:
            raise AttributeError(f"Attribute {self._name} is read-only")
        setter(instance, value)

    def __delete__(self, instance: Any) -> None:
        deleter = getattr(self._original, "__delete__", None)
        if deleter is None:
            raise AttributeError(f"Attribute {self._name} cannot be deleted")
        deleter(instance)


class _RawPyProxy:
    def __init__(self, raw: Any, profiler: Any) -> None:
        self._raw = raw
        self._profiler = profiler

    def __enter__(self) -> _RawPyProxy:
        """Record the decoder's context entry and retain the proxied decoder."""
        self._raw.__enter__()
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> Any:
        return self._raw.__exit__(exc_type, exc, traceback)

    @property
    def raw_image_visible(self) -> Any:
        with self._profiler.span("media.raw_image_visible", category="media"):
            return self._raw.raw_image_visible

    def __getattr__(self, name: str) -> Any:
        return getattr(self._raw, name)


def _file_bytes(value: Any, span: Any) -> None:
    if isinstance(value, publication.PublishedMediaFile):
        observed_file_bytes = value.published_size_bytes
    elif isinstance(value, uploads_module.UploadedMediaFile):
        observed_file_bytes = value.uploaded_size_bytes
    else:
        observed_file_bytes = value.media_size_bytes
    if isinstance(observed_file_bytes, int):
        span.attributes["logical_bytes"] = observed_file_bytes


def _identity_file_operations(profiler: Any, stack: ExitStack) -> None:
    for name, file_operation_callback in (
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
        profiler.patch_callable(
            stack,
            file_operation_callback,
            f"file.{name}",
            category="file",
        )
    for name, file_operation_callback in (
        ("rename_noreplace", core_files.rename_without_replacement),
        ("write_bytes_atomic", core_files.write_atomic_bytes),
    ):
        profiler.patch_callable(stack, file_operation_callback, f"file.{name}", category="file")
    profiler.patch_callable(stack, core_paths.resolve_checked_path, "file.checked_path", category="file")
    profiler.patch_callable(stack, paths.validate_media_directory, "file.check_directory", category="file")
    profiler.patch_attribute(
        stack,
        paths.ManagedMediaPaths,
        "ensure_media_directory",
        "file.ensure_directory",
        category="file",
    )


def _storage_file_operations(profiler: Any, stack: ExitStack) -> None:
    profiler.patch_callable(
        stack,
        directories.rename_directory_verified,
        "file.rename_directory_verified",
        category="file",
        static_attributes={"stage": "final"},
    )
    profiler.patch_callable(
        stack,
        directories.rename_asset_directory,
        "file.rename_asset_directory",
        category="file",
        static_attributes={"stage": "final"},
    )
    for name, file_operation_callback, stage, after in (
        ("write_stage", staging.write_staged_file, "staging", _file_bytes),
        ("write_image_payload", staging.write_image_payload, "staging", _file_bytes),
        ("stage_copy", staging.stage_source_copy, "staging", _file_bytes),
        ("discard_staged", staging.remove_staged_file, "cleanup", None),
    ):
        profiler.patch_callable(
            stack,
            file_operation_callback,
            f"file.{name}",
            category="file",
            static_attributes={"stage": stage},
            after=after,
        )
    profiler.patch_attribute(
        stack,
        staging._StageBudgetWriter,
        "write",
        "file.stream_write",
        category="file",
        static_attributes={"stage": "staging", "operation": "write"},
        attributes=lambda args, _kwargs: {"logical_bytes": len(args[1]) if len(args) > 1 else None},
    )
    for name, file_operation_callback, stage, after, contextmanager in (
        ("source_fingerprint", reading.read_source_fingerprint, "source", None, False),
        ("open_source", reading.open_verified_source, "source", None, True),
        ("inspect", reading.read_managed_file_identity, None, None, False),
        ("list_asset_entries", reading.list_asset_entries, None, None, False),
        ("copy_out", reading.copy_managed_file, "export", _file_bytes, False),
        ("verify_export_directory", reading.verify_export_directory, "export", None, False),
        ("open_read", reading.open_managed_file, None, None, True),
    ):
        profiler.patch_callable(
            stack,
            file_operation_callback,
            f"file.{name}",
            category="file",
            contextmanager=contextmanager,
            static_attributes={"stage": stage} if stage else None,
            after=after,
        )
    profiler.patch_callable(
        stack,
        reading.read_authorized_source_identity,
        "file.source_fingerprint",
        category="file",
        static_attributes={"stage": "source"},
    )
    for name, file_operation_callback, stage, after in (
        ("create_asset_stage", publication.create_asset_stage, "staging", None),
        ("add_staged_file", publication.add_staged_file, "final", None),
        ("publish_asset_stage", publication.publish_asset_stage, "final", None),
        ("publish", publication.publish_staged_file, "final", _file_bytes),
        ("discard_asset_stage", publication.remove_asset_stage, "cleanup", None),
    ):
        profiler.patch_callable(
            stack,
            file_operation_callback,
            f"file.{name}",
            category="file",
            static_attributes={"stage": stage},
            after=after,
        )
    for name, file_operation_callback, stage in (
        ("stage_asset_removal", storage_deletions.stage_asset_removal, "cleanup"),
        ("purge_asset_removal", storage_deletions.remove_staged_asset, "cleanup"),
        ("restore_asset_removal", storage_deletions.restore_asset_removal, "cleanup"),
    ):
        profiler.patch_callable(
            stack,
            file_operation_callback,
            f"file.{name}",
            category="file",
            static_attributes={"stage": stage},
        )
    profiler.patch_callable(
        stack,
        uploads_module.create_upload_writer,
        "file.begin_upload",
        category="file",
        static_attributes={"stage": "upload"},
    )
    profiler.patch_callable(
        stack,
        uploads_module.release_uploaded_file,
        "file.release_upload",
        category="file",
        static_attributes={"stage": "cleanup"},
    )
    profiler.patch_callable(
        stack,
        uploads_module.remove_expired_uploads,
        "file.cleanup_expired_uploads",
        category="file",
        static_attributes={"stage": "cleanup"},
    )
    profiler.patch_attribute(
        stack,
        uploads_module.BoundedUploadWriter,
        "write_upload_chunk",
        "file.upload.write",
        category="file",
        static_attributes={"stage": "upload", "operation": "write"},
        attributes=lambda args, _kwargs: {"logical_bytes": len(args[1]) if len(args) > 1 else None},
    )
    profiler.patch_attribute(
        stack,
        uploads_module.BoundedUploadWriter,
        "finish_upload_file",
        "file.upload.finish",
        category="file",
        static_attributes={"stage": "upload"},
        after=_file_bytes,
    )
    profiler.patch_attribute(
        stack,
        uploads_module.BoundedUploadWriter,
        "cancel_upload_write",
        "file.upload.abort",
        category="file",
        static_attributes={"stage": "cleanup"},
    )


def _decoder_boundaries(profiler: Any, stack: ExitStack) -> None:
    """Instrument the media decoders for the duration of this measurement."""
    import rawpy
    import tifffile
    from astropy.io import fits as astropy_fits
    from PIL import Image

    profiler.patch_attribute(stack, Image, "open", "media.pillow_open", category="media")
    profiler.patch_attribute(stack, Image.Image, "load", "media.pillow_load", category="media")
    profiler.patch_attribute(stack, Image.Image, "tobytes", "media.pillow_tobytes", category="media")
    profiler.patch_attribute(stack, Image.Image, "convert", "media.pillow_convert", category="media")
    profiler.patch_attribute(stack, tifffile.TiffPage, "asarray", "media.tifffile_asarray", category="media")
    open_raw = profiler.wrap(rawpy.imread, "media.rawpy_open", category="media")
    stack.enter_context(patch.object(rawpy, "imread", lambda *args, **kwargs: _RawPyProxy(open_raw(*args, **kwargs), profiler)))
    for target in (astropy_fits.PrimaryHDU, astropy_fits.ImageHDU):
        stack.enter_context(patch.object(target, "data", _ProfiledDescriptor(target.data, profiler, "media.astropy_hdu_data")))
    try:
        import imagecodecs
    except ImportError:
        return
    for name in ("png_decode", "apng_decode"):
        if hasattr(imagecodecs, name):
            profiler.patch_attribute(stack, imagecodecs, name, f"media.imagecodecs_{name}", category="media")


def _media_and_workflow(profiler: Any, stack: ExitStack) -> None:
    profiler.patch_attribute(
        stack,
        database_transaction_module.DatabaseTransactionManager,
        "open_read_session",
        "db.transaction.read",
        category="db",
        contextmanager=True,
    )
    profiler.patch_attribute(
        stack,
        database_transaction_module.DatabaseTransactionManager,
        "open_write_transaction",
        "db.transaction.write",
        category="db",
        contextmanager=True,
    )
    profiler.patch_attribute(
        stack, database_transaction_module.DatabaseTransactionManager, "_publish_committed_changes", "db.publish_changes", category="db"
    )
    profiler.patch_attribute(stack, database_transaction_module, "_commit_write_transaction", "db.commit", category="db")
    profiler.patch_attribute(stack, database_transaction_module, "verify_database_identity", "db.identity_verify", category="db")
    profiler.patch_callable(
        stack,
        database_catalog_schema.verify_database_identity,
        "db.identity_verify",
        category="db",
    )
    profiler.patch_callable(
        stack,
        import_preview.build_import_preview,
        "workflow.import.preview",
        category="workflow",
        after=lambda value, span: span.attributes.update(
            {
                "allowed": getattr(value, "allowed", None),
                "items": getattr(value, "total", None),
                "planned_assets": getattr(value, "planned_asset_count", None),
            }
        ),
    )
    profiler.patch_callable(stack, import_commit.commit_import_plan, "workflow.import.commit", category="workflow")
    profiler.patch_callable(stack, import_commit._run_import, "workflow.import.execute", category="workflow")
    profiler.patch_callable(stack, import_generated.stage_members, "workflow.import.stage_members", category="workflow")
    profiler.patch_callable(stack, import_publish._publish_unit, "workflow.import.publish_unit", category="workflow")
    profiler.patch_callable(
        stack,
        import_publish._publish_image_batch,
        "workflow.import.publish_image_batch",
        category="workflow",
    )
    profiler.patch_callable(stack, import_prepare.prepare_import_file, "workflow.import.prepare_file", category="workflow")
    profiler.patch_callable(stack, import_prepare._convert, "media.convert", category="media")
    profiler.patch_callable(
        stack,
        import_prepare.open_conversion_window,
        "workflow.import.conversion_window",
        category="workflow",
        contextmanager=True,
    )
    profiler.patch_callable(stack, import_append._append_unit, "workflow.import.append_unit", category="workflow")
    profiler.patch_callable(stack, import_retry.retry_import_operation, "workflow.import.retry", category="workflow")
    profiler.patch_callable(stack, media_operations.cancel_media_operation, "workflow.operation.cancel", category="workflow")
    profiler.patch_callable(stack, media_export.schedule_asset_export, "workflow.export", category="workflow")
    profiler.patch_callable(stack, media_repair.restore_managed_media_file, "workflow.repair", category="workflow")
    profiler.patch_callable(stack, media_repair._run_repair_operation, "workflow.repair.execute", category="workflow")
    profiler.patch_callable(stack, receipts.read_import_receipt, "workflow.import.receipt", category="workflow")
    profiler.patch_callable(stack, decoding.convert_to_fits, "media.convert_to_fits", category="media")
    profiler.patch_callable(stack, fits_codec._build_native_pixels, "media.native_pixels", category="media")
    profiler.patch_callable(stack, decoding.fits.read_pixels, "media.read_pixels", category="media")
    profiler.patch_callable(stack, decoding.probe_media_input, "media.probe", category="media")
    profiler.patch_callable(stack, raster_codec.read_raster_pixels, "media.read_raster", category="media")
    profiler.patch_callable(stack, video_codec.convert_to_ser, "media.convert_to_ser", category="media")
    profiler.patch_callable(stack, video_codec._decode_video_frames, "media.video_frames", category="media")
    profiler.patch_callable(stack, video_codec.stream_ser_frame_views, "media.ser_frames", category="media")
    profiler.patch_callable(stack, video_codec.write_ser_stream, "media.write_ser", category="media")
    profiler.patch_callable(stack, media_preview.render_asset_preview, "media.render_preview", category="media")
    profiler.patch_attribute(
        stack,
        fits_codec.np,
        "ascontiguousarray",
        "media.ascontiguousarray",
        category="media",
    )
    _decoder_boundaries(profiler, stack)
    try:
        import fitsio
        import fitsio.hdu.image as fitsio_image
    except ImportError:
        return
    profiler.patch_attribute(stack, fitsio.FITS, "create_image_hdu", "media.fits_create_hdu", category="media")
    profiler.patch_attribute(stack, fitsio.FITS, "read_raw", "media.fits_read_raw", category="media")
    profiler.patch_attribute(stack, fitsio_image.ImageHDU, "delete_keys", "media.fits_delete_comments", category="media")
    profiler.patch_attribute(
        stack,
        fitsio_image.ImageHDU,
        "write",
        "media.fits_write_hdu",
        category="media",
    )
    profiler.patch_attribute(stack, fitsio.FITS, "write", "media.fits_encode", category="media")


def _entrypoints(profiler: Any, stack: ExitStack) -> None:
    from astrophoto.api import request as api_request
    from astrophoto.api import response as api_response
    from astrophoto.api.middleware import security as api_security
    from astrophoto.mcp import discovery as mcp_discovery
    from astrophoto.mcp import entrypoints
    from astrophoto.services.media.recovery import startup as recovery_startup

    profiler.patch_callable(stack, api_security.authorize, "http.authorize", category="http")
    profiler.patch_callable(stack, api_request.read_json_body, "http.body", category="http")
    profiler.patch_attribute(stack, api_request.RequestData, "parse", "http.parse", category="http")
    profiler.patch_callable(stack, api_response.encode_result, "http.encode", category="http")
    profiler.patch_attribute(stack, entrypoints.Entry, "run", "mcp.entry.run", category="mcp")
    for name in ("available", "describe", "call"):
        profiler.patch_attribute(
            stack,
            mcp_discovery.Catalog,
            name,
            f"mcp.catalog.{name}",
            category="mcp",
        )
    profiler.patch_callable(
        stack,
        recovery_startup.recover_startup_operations,
        "workflow.recovery.startup",
        category="workflow",
    )


def instrument_astrophoto(profiler: Any, stack: ExitStack, *, include_services: bool) -> None:
    _identity_file_operations(profiler, stack)
    _storage_file_operations(profiler, stack)
    _media_and_workflow(profiler, stack)
    _entrypoints(profiler, stack)
    if include_services:
        for class_ in (
            EquipmentProfileService,
            EquipmentSetupService,
            asset_service.AssetLibraryService,
            asset_preview.AssetPreviewService,
        ):
            module_name = class_.__module__.split("astrophoto.")[-1]
            for name, _member in inspect.getmembers(class_, inspect.isfunction):
                if name.startswith("_"):
                    continue
                profiler.patch_attribute(
                    stack,
                    class_,
                    name,
                    f"service.{module_name.rsplit('.', 1)[-1]}.{name}",
                    category="service",
                )
