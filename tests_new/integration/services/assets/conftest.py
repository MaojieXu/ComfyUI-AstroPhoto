from types import SimpleNamespace

import pytest

from astrophoto_new.database.models.assets import Asset, ManagedFile
from astrophoto_new.services.equipment.devices import EquipmentService
from astrophoto_new.services.equipment.setups import EquipmentSetupService
from astrophoto_new.services.equipment.tokens import EquipmentTokens


@pytest.fixture
def services(database, asset_service, asset_files):
    tokens = EquipmentTokens("asset-service-test", database.instance_id)
    return SimpleNamespace(
        assets=asset_service,
        equipment=EquipmentService(database, tokens),
        equipment_setups=EquipmentSetupService(database, tokens),
        files=asset_files,
    )


@pytest.fixture
def asset_factory(database):
    def create(*, media_type="image", name="Target", camera_id=None, equipment_setup_id=None, role="capture", exposure_s=10.0, files=1):
        with database.write() as tx:
            asset = Asset(
                media_type=media_type,
                origin="imported",
                name=name,
                name_key=name.casefold(),
                role=role,
                frame_type="light",
                is_calibrated=False,
                target="M31",
                exposure_s=exposure_s,
                camera_id=camera_id,
                equipment_setup_id=equipment_setup_id,
            )
            tx.session.add(asset)
            tx.session.flush()
            asset_id = asset.id
            for position in range(files):
                tx.session.add(
                    ManagedFile(
                        asset_id=asset_id,
                        position=position,
                        original_filename=f"frame-{position + 1}.fits",
                        stored_filename=f"frame-{position + 1}.fits",
                        stored_name_key=f"frame-{position + 1}.fits",
                        file_format="fits",
                        size_bytes=100,
                        pixel_representation="mono",
                        registered_fingerprint={"size_bytes": 100, "modified_ns": 1, "device": 1, "inode": position + 1},
                        media_properties={},
                        conversion={"source_format": "fits", "conversion_method": "copy"},
                    )
                )
            tx.session.flush()
        return asset_id

    return create
