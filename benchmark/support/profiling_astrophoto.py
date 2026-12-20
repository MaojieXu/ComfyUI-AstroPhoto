"""AstroPhoto-specific instrumentation targets for profile and trace modes."""

from __future__ import annotations

import inspect
from contextlib import ExitStack
from typing import Any

from astrophoto_new.core import files as core_files
from astrophoto_new.core import paths as core_paths
from astrophoto_new.database import schema as database_schema
from astrophoto_new.database import session as db_session
from astrophoto_new.services.assets import preview as asset_preview
from astrophoto_new.services.assets import service as asset_service
from astrophoto_new.services.equipment.devices import EquipmentService
from astrophoto_new.services.equipment.setups import EquipmentSetupService
from astrophoto_new.services.media import decoding
from astrophoto_new.services.media import operations as media_operations
from astrophoto_new.services.media import preview as media_preview
from astrophoto_new.services.media import receipts
from astrophoto_new.services.media.decoding import fits as fits_codec
from astrophoto_new.services.media.decoding import raster as raster_codec
from astrophoto_new.services.media.decoding import video as video_codec
from astrophoto_new.services.media.exports import export as media_export
from astrophoto_new.services.media.imports import append as import_append
from astrophoto_new.services.media.imports import commit as import_commit
from astrophoto_new.services.media.imports import generated as import_generated
from astrophoto_new.services.media.imports import prepare as import_prepare
from astrophoto_new.services.media.imports import preview as import_preview
from astrophoto_new.services.media.imports import publish as import_publish
from astrophoto_new.services.media.imports import retry as import_retry
from astrophoto_new.services.media import repair as media_repair
from astrophoto_new.services.projects import ProjectService
from astrophoto_new.storage.media import deletions as storage_deletions
from astrophoto_new.storage.media import directories, identity, paths, publication, reading, staging
from astrophoto_new.storage.media import uploads as uploads_module


def _file_bytes(value: Any, span: Any) -> None:
    size = getattr(value, "size_bytes", None)
    if isinstance(size, int):
        span.attributes["logical_bytes"] = size


def _identity_file_operations(profiler: Any, stack: ExitStack) -> None:
    for name in (
        "file_identity",
        "regular_file",
        "directory_identity",
        "list_directory_entries",
        "verify_manifest",
        "move_owned_file",
        "assert_identity",
        "written_identity",
        "unlink_owned_file",
        "remove_partial",
    ):
        profiler.patch_callable(
            stack,
            getattr(identity, name),
            f"file.{name}",
            category="file",
        )
    for name in ("rename_noreplace", "write_bytes_atomic"):
        profiler.patch_callable(stack, getattr(core_files, name), f"file.{name}", category="file")
    profiler.patch_callable(stack, core_paths.checked_path, "file.checked_path", category="file")
    profiler.patch_callable(stack, paths.check_directory, "file.check_directory", category="file")
    profiler.patch_attribute(
        stack,
        paths.ManagedMediaFiles,
        "ensure_directory",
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
    profiler.patch_callable(
        stack,
        directories.create_asset_directory,
        "file.create_asset_directory",
        category="file",
        static_attributes={"stage": "final"},
    )
    for name, stage, after in (
        ("write_stage", "staging", _file_bytes),
        ("write_image_payload", "staging", _file_bytes),
        ("stage_copy", "staging", _file_bytes),
        ("discard_staged", "cleanup", None),
    ):
        profiler.patch_callable(
            stack,
            getattr(staging, name),
            f"file.{name}",
            category="file",
            static_attributes={"stage": stage},
            after=after,
        )
    profiler.patch_attribute(
        stack,
        staging._BudgetedWriter,
        "write",
        "file.stream_write",
        category="file",
        static_attributes={"stage": "staging", "operation": "write"},
        attributes=lambda args, _kwargs: {"logical_bytes": len(args[1]) if len(args) > 1 else None},
    )
    for name, stage, after, contextmanager in (
        ("source_fingerprint", "source", None, False),
        ("open_source", "source", None, True),
        ("inspect", None, None, False),
        ("list_asset_entries", None, None, False),
        ("copy_out", "export", _file_bytes, False),
        ("verify_export_directory", "export", None, False),
        ("open_read", None, None, True),
    ):
        original = getattr(reading, name)
        profiler.patch_callable(
            stack,
            original,
            f"file.{name}",
            category="file",
            contextmanager=contextmanager,
            static_attributes={"stage": stage} if stage else None,
            after=after,
        )
    for name, stage, after in (
        ("create_asset_stage", "staging", None),
        ("add_staged_file", "final", None),
        ("verify_asset_stage", "final", None),
        ("publish_asset_stage", "final", None),
        ("publish", "final", None),
        ("discard_asset_stage", "cleanup", None),
    ):
        profiler.patch_callable(
            stack,
            getattr(publication, name),
            f"file.{name}",
            category="file",
            static_attributes={"stage": stage},
            after=after,
        )
    for name, stage in (
        ("stage_asset_removal", "cleanup"),
        ("purge_asset_removal", "cleanup"),
        ("restore_asset_removal", "cleanup"),
    ):
        profiler.patch_callable(
            stack,
            getattr(storage_deletions, name),
            f"file.{name}",
            category="file",
            static_attributes={"stage": stage},
        )
    profiler.patch_callable(
        stack,
        uploads_module.begin_upload,
        "file.begin_upload",
        category="file",
        static_attributes={"stage": "upload"},
    )
    profiler.patch_callable(
        stack,
        uploads_module.release_upload,
        "file.release_upload",
        category="file",
        static_attributes={"stage": "cleanup"},
    )
    profiler.patch_callable(
        stack,
        uploads_module.cleanup_expired_uploads,
        "file.cleanup_expired_uploads",
        category="file",
        static_attributes={"stage": "cleanup"},
    )
    profiler.patch_attribute(
        stack,
        uploads_module.UploadWriter,
        "write",
        "file.upload.write",
        category="file",
        static_attributes={"stage": "upload", "operation": "write"},
        attributes=lambda args, _kwargs: {"logical_bytes": len(args[1]) if len(args) > 1 else None},
    )
    profiler.patch_attribute(
        stack,
        uploads_module.UploadWriter,
        "finish",
        "file.upload.finish",
        category="file",
        static_attributes={"stage": "upload"},
        after=_file_bytes,
    )
    profiler.patch_attribute(
        stack,
        uploads_module.UploadWriter,
        "abort",
        "file.upload.abort",
        category="file",
        static_attributes={"stage": "cleanup"},
    )


def _media_and_workflow(profiler: Any, stack: ExitStack) -> None:
    profiler.patch_attribute(
        stack,
        db_session.Database,
        "read",
        "db.transaction.read",
        category="db",
        contextmanager=True,
    )
    profiler.patch_attribute(
        stack,
        db_session.Database,
        "write",
        "db.transaction.write",
        category="db",
        contextmanager=True,
    )
    profiler.patch_attribute(stack, db_session.Database, "_publish_changes", "db.publish_changes", category="db")
    profiler.patch_attribute(stack, db_session, "_commit", "db.commit", category="db")
    profiler.patch_attribute(stack, db_session, "verify_identity", "db.identity_verify", category="db")
    profiler.patch_callable(
        stack,
        database_schema.verify_identity,
        "db.identity_verify",
        category="db",
    )
    profiler.patch_callable(
        stack,
        import_preview.preview,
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
    profiler.patch_callable(stack, import_commit.commit, "workflow.import.commit", category="workflow")
    profiler.patch_callable(stack, import_commit._run_import, "workflow.import.execute", category="workflow")
    profiler.patch_callable(stack, import_generated.stage_members, "workflow.import.stage_members", category="workflow")
    profiler.patch_callable(stack, import_publish._publish_unit, "workflow.import.publish_unit", category="workflow")
    profiler.patch_callable(stack, import_prepare.prepare_file, "workflow.import.prepare_file", category="workflow")
    profiler.patch_callable(stack, import_prepare._convert, "media.convert", category="media")
    profiler.patch_callable(
        stack,
        import_prepare.conversion_window,
        "workflow.import.conversion_window",
        category="workflow",
        contextmanager=True,
    )
    profiler.patch_callable(stack, import_append._append_unit, "workflow.import.append_unit", category="workflow")
    profiler.patch_callable(stack, import_retry.retry_import, "workflow.import.retry", category="workflow")
    profiler.patch_callable(stack, media_operations.cancel, "workflow.operation.cancel", category="workflow")
    profiler.patch_callable(stack, media_export.export_asset, "workflow.export", category="workflow")
    profiler.patch_callable(stack, media_repair.repair_file, "workflow.repair", category="workflow")
    profiler.patch_callable(stack, media_repair._run_repair, "workflow.repair.execute", category="workflow")
    profiler.patch_callable(stack, receipts.import_receipt, "workflow.import.receipt", category="workflow")
    profiler.patch_callable(stack, decoding.convert_to_fits, "media.convert_to_fits", category="media")
    profiler.patch_callable(stack, decoding.fits.read_pixels, "media.read_pixels", category="media")
    profiler.patch_callable(stack, decoding.probe, "media.probe", category="media")
    profiler.patch_callable(stack, raster_codec.read_raster, "media.read_raster", category="media")
    profiler.patch_callable(stack, video_codec.convert_to_ser, "media.convert_to_ser", category="media")
    profiler.patch_callable(stack, video_codec._frames, "media.video_frames", category="media")
    profiler.patch_callable(stack, video_codec.iter_ser_frames, "media.ser_frames", category="media")
    profiler.patch_callable(stack, video_codec.write_ser, "media.write_ser", category="media")
    profiler.patch_callable(stack, media_preview.render_preview, "media.render_preview", category="media")
    profiler.patch_attribute(
        stack,
        fits_codec.np,
        "ascontiguousarray",
        "media.ascontiguousarray",
        category="media",
    )
    try:
        import fitsio
        import fitsio.hdu.image as fitsio_image
    except ImportError:
        return
    profiler.patch_attribute(
        stack,
        fitsio_image.ImageHDU,
        "write",
        "media.fits_write_hdu",
        category="media",
    )
    profiler.patch_attribute(stack, fitsio.FITS, "write", "media.fits_encode", category="media")


def _entrypoints(profiler: Any, stack: ExitStack) -> None:
    from astrophoto_new.api import request as api_request
    from astrophoto_new.api import response as api_response
    from astrophoto_new.api.middleware import security as api_security
    from astrophoto_new.mcp import discovery as mcp_discovery
    from astrophoto_new.mcp import entrypoints
    from astrophoto_new.services.media.recovery import startup as recovery_startup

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
        recovery_startup.recover_startup,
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
            EquipmentService,
            EquipmentSetupService,
            asset_service.AssetService,
            ProjectService,
            asset_preview.AssetPreviewService,
        ):
            module_name = class_.__module__.split("astrophoto_new.")[-1]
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
