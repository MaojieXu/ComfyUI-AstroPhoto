"""Exercise asset filtering and versioned writes against a real library."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from tests.support.media import create_test_asset_directory

from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.database.models.equipment import EquipmentProfileRecord
from astrophoto.domain.equipment import normalize_search_name_key
from astrophoto.schemas.assets import AssetMetadataPatchInput, AssetPageQueryInput
from astrophoto.services.assets.service import AssetLibraryService
from astrophoto.services.assets.tokens import AssetTokenManager
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.media import ManagedMediaPaths
from astrophoto.storage.media import reading as managed_file_reader


def test_asset_detail_preserves_media_type_and_file_count(asset_record_service, asset_record_factory):
    asset_test_cases = [
        ("Single", "image", 1),
        ("Series", "sequence", 3),
        ("Movie", "video", 1),
    ]
    created_asset_identifiers = [
        asset_record_factory(
            asset_media_type=asset_media_type,
            requested_asset_name=requested_asset_name,
            registered_file_count=registered_file_count,
        )
        for requested_asset_name, asset_media_type, registered_file_count in asset_test_cases
    ]

    asset_detail_results = [
        asset_record_service.read_asset_detail(created_asset_identifier) for created_asset_identifier in created_asset_identifiers
    ]

    assert [(asset_detail_record.asset_media_type, asset_detail_record.asset_file_count) for asset_detail_record in asset_detail_results] == [
        ("image", 1),
        ("sequence", 3),
        ("video", 1),
    ]


def test_camera_filter_returns_only_assets_with_selected_camera(isolated_transaction_manager, asset_record_service, asset_record_factory):
    with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
        first_camera_record = EquipmentProfileRecord(
            equipment_profile_name="Camera A",
            equipment_name_key=normalize_search_name_key("Camera A"),
            equipment_profile_equipment_type="camera",
            equipment_profile_product_name="Model",
        )
        second_camera_record = EquipmentProfileRecord(
            equipment_profile_name="Camera B",
            equipment_name_key=normalize_search_name_key("Camera B"),
            equipment_profile_equipment_type="camera",
            equipment_profile_product_name="Model",
        )
        database_write_transaction.database_write_session.add_all([first_camera_record, second_camera_record])
        database_write_transaction.database_write_session.flush()
        first_camera_identifier = first_camera_record.equipment_profile_id
        second_camera_identifier = second_camera_record.equipment_profile_id
    selected_asset_identifier = asset_record_factory(
        requested_asset_name="Selected",
        camera_equipment_identifier=first_camera_identifier,
    )
    asset_record_factory(
        requested_asset_name="Other",
        camera_equipment_identifier=second_camera_identifier,
    )
    asset_record_factory(requested_asset_name="Unspecified")

    camera_filter_page = asset_record_service.list_asset_summaries(AssetPageQueryInput(camera_id=first_camera_identifier))

    assert camera_filter_page.total_item_count == 1
    assert [asset_summary_record.asset_record_identifier for asset_summary_record in camera_filter_page.page_item_records] == [selected_asset_identifier]


def test_stale_metadata_update_preserves_first_commit(asset_record_service, asset_record_factory):
    target_asset_identifier = asset_record_factory(requested_asset_name="Target")

    committed_write_receipt = asset_record_service.update_asset_details(
        target_asset_identifier,
        AssetMetadataPatchInput(expected_version=1, notes="First writer"),
    )
    with pytest.raises(AstroPhotoError) as stale_version_error:
        asset_record_service.update_asset_details(
            target_asset_identifier,
            AssetMetadataPatchInput(expected_version=1, notes="Stale writer"),
        )

    current_asset_detail = asset_record_service.read_asset_detail(target_asset_identifier)
    assert isinstance(committed_write_receipt, CommittedWriteReceipt)
    assert committed_write_receipt.confirmed_write_result.asset_row_version == 2
    assert stale_version_error.value.application_error_code is ApplicationErrorCode.REVISION_CONFLICT
    assert current_asset_detail.asset_row_version == 2
    assert current_asset_detail.asset_notes_text == "First writer"


def test_simultaneous_same_version_updates_commit_once(application_database_endpoint, tmp_path):
    database_transaction_manager = DatabaseTransactionManager(
        application_database_endpoint,
        library_instance_id="first",
        database_runtime_settings=RuntimeDatabaseSettings(lock_timeout_seconds=3),
    )
    concurrent_storage_root = tmp_path / "concurrent-storage"
    concurrent_storage_root.mkdir()
    managed_media_paths = ManagedMediaPaths(LibraryStorageLayout(concurrent_storage_root))
    asset_library_service = AssetLibraryService(
        database_transaction_manager,
        AssetTokenManager(
            "phase2-concurrency",
            database_transaction_manager.library_instance_id,
        ),
        managed_media_paths,
    )
    try:
        asset_directory_path = create_test_asset_directory(managed_media_paths, "image", "Concurrent")
        source_frame_path = asset_directory_path / "frame.fit"
        source_frame_path.write_bytes(b"fits-frame")
        registered_file_identity = managed_file_reader.read_managed_file_identity(
            managed_media_paths,
            managed_media_paths.build_asset_relative_key("image", "Concurrent", source_frame_path.name),
        )
        with database_transaction_manager.open_write_transaction() as database_write_transaction:
            managed_asset_record = MediaAssetRecord(
                asset_media_type="image",
                media_asset_origin="imported",
                media_asset_name="Concurrent",
                asset_name_key=normalize_search_name_key("Concurrent"),
                media_asset_role="capture",
                asset_frame_type="light",
                is_asset_calibrated=False,
            )
            database_write_transaction.database_write_session.add(managed_asset_record)
            database_write_transaction.database_write_session.flush()
            created_asset_identifier = managed_asset_record.media_asset_id
            database_write_transaction.database_write_session.add(
                ManagedFileRecord(
                    media_asset_id=created_asset_identifier,
                    managed_file_position=0,
                    managed_file_original_filename=source_frame_path.name,
                    managed_file_stored_filename=source_frame_path.name,
                    stored_name_key=source_frame_path.name.casefold(),
                    managed_file_format="fits",
                    managed_file_size_bytes=registered_file_identity.media_size_bytes,
                    managed_file_pixel_representation="mono",
                    managed_file_registered_fingerprint=registered_file_identity.encode_file_identity(),
                    managed_file_media_properties={},
                    managed_file_conversion={"source_format": "fits", "conversion_method": "copy"},
                )
            )

        update_start_barrier = Barrier(2)

        def update_asset_notes(submitted_notes_text):
            """Apply one racing notes update against the same asset version.

            Args:
                submitted_notes_text: Notes text sent by this competing writer.

            Returns:
                Committed write receipt or business rejection raised by the update.
            """
            update_start_barrier.wait(timeout=2)
            try:
                return asset_library_service.update_asset_details(
                    created_asset_identifier,
                    AssetMetadataPatchInput(expected_version=1, notes=submitted_notes_text),
                )
            except AstroPhotoError as business_error_result:
                return business_error_result

        with ThreadPoolExecutor(max_workers=2) as worker_thread_executor:
            asset_write_results = list(worker_thread_executor.map(update_asset_notes, ("Writer A", "Writer B")))

        committed_write_receipts = [
            write_attempt_result for write_attempt_result in asset_write_results if isinstance(write_attempt_result, CommittedWriteReceipt)
        ]
        rejected_write_errors = [
            write_attempt_result for write_attempt_result in asset_write_results if isinstance(write_attempt_result, AstroPhotoError)
        ]
        assert len(committed_write_receipts) == len(rejected_write_errors) == 1
        assert rejected_write_errors[0].application_error_code is ApplicationErrorCode.REVISION_CONFLICT
        current_asset_detail = asset_library_service.read_asset_detail(created_asset_identifier)
        assert current_asset_detail.asset_row_version == committed_write_receipts[0].confirmed_write_result.asset_row_version == 2
        assert current_asset_detail.asset_notes_text == committed_write_receipts[0].confirmed_write_result.asset_notes_text
    finally:
        database_transaction_manager.close_database_engines()
