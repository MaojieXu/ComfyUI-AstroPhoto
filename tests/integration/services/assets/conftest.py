"""Provide isolated Asset service and persistent-record fixtures for direct tests."""

from types import SimpleNamespace

import pytest

from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokenCodec


@pytest.fixture
def asset_test_services(
    isolated_transaction_manager,
    asset_record_service,
    managed_media_paths,
):
    """Compose asset, equipment, and storage services over one isolated library.

    Args:
        isolated_transaction_manager: Isolated database shared by each service.
        asset_record_service: Asset service bound to the same database.
        managed_media_paths: Managed paths bound to the same temporary root.
    """
    equipment_token_codec = EquipmentTokenCodec("asset-service-test", isolated_transaction_manager.library_instance_id)
    return SimpleNamespace(
        assets=asset_record_service,
        equipment=EquipmentProfileService(isolated_transaction_manager, equipment_token_codec),
        equipment_setups=EquipmentSetupService(isolated_transaction_manager, equipment_token_codec),
        files=managed_media_paths,
    )


@pytest.fixture
def asset_record_factory(isolated_transaction_manager):
    """Create a persistent asset with configurable registered file rows.

    Args:
        isolated_transaction_manager: Isolated database receiving test records.
    """

    def create_asset_record(
        *,
        asset_media_type="image",
        requested_asset_name="Target",
        camera_equipment_identifier=None,
        equipment_setup_id=None,
        asset_role_name="capture",
        capture_exposure_seconds=10.0,
        registered_file_count=1,
    ):
        """Insert one asset and its registered files for a focused test case.

        Args:
            asset_media_type: Stored asset category.
            requested_asset_name: Display name and directory name for the record.
            camera_equipment_identifier: Optional camera identifier to associate.
            equipment_setup_id: Optional setup identifier to associate.
            asset_role_name: Stored asset role.
            capture_exposure_seconds: Stored per-file exposure in seconds.
            registered_file_count: Number of file rows to register.

        Returns:
            Identifier of the created asset row.
        """
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            managed_asset_record = MediaAssetRecord(
                asset_media_type=asset_media_type,
                media_asset_origin="imported",
                media_asset_name=requested_asset_name,
                asset_name_key=requested_asset_name.casefold(),
                media_asset_role=asset_role_name,
                asset_frame_type="light",
                is_asset_calibrated=False,
                media_asset_target="M31",
                asset_exposure_seconds=capture_exposure_seconds,
                media_asset_camera_id=camera_equipment_identifier,
                equipment_setup_id=equipment_setup_id,
            )
            database_write_transaction.database_write_session.add(managed_asset_record)
            database_write_transaction.database_write_session.flush()
            created_asset_identifier = managed_asset_record.media_asset_id
            for registered_file_position in range(registered_file_count):
                database_write_transaction.database_write_session.add(
                    ManagedFileRecord(
                        media_asset_id=created_asset_identifier,
                        managed_file_position=registered_file_position,
                        managed_file_original_filename=f"frame-{registered_file_position + 1}.fits",
                        managed_file_stored_filename=f"frame-{registered_file_position + 1}.zarr",
                        stored_name_key=f"frame-{registered_file_position + 1}.zarr",
                        managed_file_format="zarr",
                        managed_file_size_bytes=100,
                        managed_file_pixel_representation="mono",
                        managed_file_registered_fingerprint={
                            "size_bytes": 100,
                            "modified_ns": 1,
                            "device": 1,
                            "inode": registered_file_position + 1,
                        },
                        managed_file_media_properties={},
                        managed_file_conversion={"source_format": "fits", "conversion_method": "blosc_bitshuffle_lz4", "level": 1},
                    )
                )
            database_write_transaction.database_write_session.flush()
        return created_asset_identifier

    return create_asset_record
