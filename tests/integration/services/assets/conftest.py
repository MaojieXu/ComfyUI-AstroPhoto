from types import SimpleNamespace

import pytest

from astrophoto.database.models.assets import ManagedFileRecord, MediaAssetRecord
from astrophoto.services.equipment.devices import EquipmentService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokens


@pytest.fixture
def services(isolated_transaction_manager, asset_service, asset_files):
    tokens = EquipmentTokens("asset-service-test", isolated_transaction_manager.library_instance_id)
    return SimpleNamespace(
        assets=asset_service,
        equipment=EquipmentService(isolated_transaction_manager, tokens),
        equipment_setups=EquipmentSetupService(isolated_transaction_manager, tokens),
        files=asset_files,
    )


@pytest.fixture
def asset_factory(isolated_transaction_manager):
    def create(*, media_type="image", name="Target", camera_id=None, equipment_setup_id=None, role="capture", exposure_s=10.0, files=1):
        with isolated_transaction_manager.open_write_transaction() as tx:
            asset = MediaAssetRecord(
                asset_media_type=media_type,
                media_asset_origin="imported",
                media_asset_name=name,
                asset_name_key=name.casefold(),
                media_asset_role=role,
                asset_frame_type="light",
                is_asset_calibrated=False,
                media_asset_target="M31",
                asset_exposure_seconds=exposure_s,
                media_asset_camera_id=camera_id,
                equipment_setup_id=equipment_setup_id,
            )
            tx.database_write_session.add(asset)
            tx.database_write_session.flush()
            asset_id = asset.media_asset_id
            for position in range(files):
                tx.database_write_session.add(
                    ManagedFileRecord(
                        media_asset_id=asset_id,
                        managed_file_position=position,
                        managed_file_original_filename=f"frame-{position + 1}.fits",
                        managed_file_stored_filename=f"frame-{position + 1}.fits",
                        stored_name_key=f"frame-{position + 1}.fits",
                        managed_file_format="fits",
                        managed_file_size_bytes=100,
                        managed_file_pixel_representation="mono",
                        managed_file_registered_fingerprint={"size_bytes": 100, "modified_ns": 1, "device": 1, "inode": position + 1},
                        managed_file_media_properties={},
                        managed_file_conversion={"source_format": "fits", "conversion_method": "copy"},
                    )
                )
            tx.database_write_session.flush()
        return asset_id

    return create
