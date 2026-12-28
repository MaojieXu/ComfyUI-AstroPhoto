"""Library-specific archive preferences and low-frequency opt-in candidate checks."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import write_fallback_message
from ...database.models.storage_locations import ArchivePolicyRecord
from ...database.repositories.archives import has_archive_cleanup, list_archive_candidates, read_asset_storage_and_archive_usage
from ...schemas.archives import ArchiveSettingsRequest, ArchiveStatusResponse
from ...schemas.storage_actions import StorageImpactRequest, StorageTransferRequest
from ...storage.matrices import is_archive_available
from .. import LibraryServiceRegistry
from ..media.runtime import MediaLibraryService
from .impact import build_storage_impact


def read_storage_archive_status(media_runtime_service: MediaLibraryService) -> ArchiveStatusResponse:
    """Show effective machine codecs and per-library preferences.

    Args:
        media_runtime_service: Current library.
    """
    runtime_zarr_settings = media_runtime_service.media_runtime_settings.runtime_zarr_settings
    runtime_archive_settings = runtime_zarr_settings.runtime_archive_settings
    is_codec_available = is_archive_available()
    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        archive_policy_record = storage_read_session.get(ArchivePolicyRecord, 1)
        return ArchiveStatusResponse(
            version=archive_policy_record.policy_row_version if archive_policy_record else 0,
            automatic=archive_policy_record.is_auto_archive_enabled if archive_policy_record else False,
            idle_days=archive_policy_record.archive_idle_days if archive_policy_record else 30,
            idle_only=archive_policy_record.is_idle_required if archive_policy_record else True,
            available=is_codec_available,
            codec=runtime_zarr_settings.compression_codec_name,
            level=runtime_zarr_settings.compression_level_value,
            shuffle=runtime_zarr_settings.compression_shuffle_mode,
            archive_codec=runtime_archive_settings.compression_codec_name,
            archive_level=runtime_archive_settings.compression_level_value,
            cleanup_pending=has_archive_cleanup(storage_read_session),
            **read_asset_storage_and_archive_usage(storage_read_session),
        )


def update_archive_settings(
    media_runtime_service: MediaLibraryService, archive_settings_request: ArchiveSettingsRequest
) -> ArchiveStatusResponse:
    """Persist only the user-controlled policy. Never alter host codec defaults.

    Args:
        media_runtime_service: Current library.
        archive_settings_request: Reviewed automatic archive policy.
    """
    if archive_settings_request.is_auto_archive_enabled and not is_archive_available():
        raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
    with media_runtime_service.database_transaction_manager.open_write_transaction() as database_write_transaction:
        storage_write_session = database_write_transaction.database_write_session
        archive_policy_record = storage_write_session.get(ArchivePolicyRecord, 1)
        if (archive_policy_record.policy_row_version if archive_policy_record else 0) != archive_settings_request.expected_policy_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if archive_policy_record is None:
            archive_policy_record = ArchivePolicyRecord(archive_policy_id=1)
            storage_write_session.add(archive_policy_record)
        archive_policy_record.is_auto_archive_enabled = archive_settings_request.is_auto_archive_enabled
        archive_policy_record.archive_idle_days = archive_settings_request.archive_idle_days
        archive_policy_record.is_idle_required = archive_settings_request.is_idle_required
        archive_policy_record.policy_row_version = archive_settings_request.expected_policy_version + 1
    return read_storage_archive_status(media_runtime_service)


def calculate_archive_idle_cutoff_utc(archive_idle_days: int) -> str:
    """Calculate the last-use timestamp at which an asset becomes eligible for automatic archiving.

    Args:
        archive_idle_days: User-configured whole days.

    Returns:
        Inclusive UTC cutoff in the same format as the recorded last use.
    """
    return (datetime.now(UTC) - timedelta(days=archive_idle_days)).isoformat(timespec="microseconds").replace("+00:00", "Z")


def submit_automatic_archive_candidates(active_library_services: LibraryServiceRegistry) -> None:
    """Select assets by last use and submit them with the configured worker availability policy.

    Args:
        active_library_services: Live application services.
    """
    from .archive import submit_image_archive

    media_runtime_service = active_library_services.library_media_runtime
    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        archive_policy_record = storage_read_session.get(ArchivePolicyRecord, 1)
        if not archive_policy_record or not archive_policy_record.is_auto_archive_enabled:
            return
        archive_idle_cutoff_utc = calculate_archive_idle_cutoff_utc(archive_policy_record.archive_idle_days)
        archive_candidate_ids = list_archive_candidates(storage_read_session, archive_idle_cutoff_utc)
        archive_policy_version = archive_policy_record.policy_row_version
        is_idle_worker_required = archive_policy_record.is_idle_required
    if not archive_candidate_ids or not is_archive_available():
        return
    archive_impact_plan = build_storage_impact(
        active_library_services, StorageImpactRequest(action="archive", asset_ids=archive_candidate_ids)
    )
    if archive_impact_plan.storage_impact_response.storage_action_blockers:
        return
    submit_image_archive(
        active_library_services,
        StorageTransferRequest(
            action="archive",
            asset_ids=archive_candidate_ids,
            idempotency_key="archive-" + uuid4().hex,
            confirmation=archive_impact_plan.storage_impact_response.storage_confirmation_token,
        ),
        archive_policy_version=archive_policy_version,
        is_idle_worker_required=is_idle_worker_required,
        reviewed_archive_plan=archive_impact_plan,
    )


async def watch_archive_candidates(active_library_services: LibraryServiceRegistry, archive_shutdown_event: asyncio.Event) -> None:
    """Check opted-in archives, never schedule backup operations.

    Args:
        active_library_services: Services protected by the host lifetime.
        archive_shutdown_event: Stop scheduling before releasing the database.
    """
    while not archive_shutdown_event.is_set():
        try:
            await asyncio.to_thread(submit_automatic_archive_candidates, active_library_services)
        except Exception as archive_selection_error:
            write_fallback_message(f"stage=archive_selection exception={type(archive_selection_error).__name__}")
        try:
            await asyncio.wait_for(archive_shutdown_event.wait(), timeout=3600)
        except TimeoutError:
            continue
