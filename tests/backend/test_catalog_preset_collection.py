from uuid import uuid4

import pytest
from sqlalchemy import select

from astrophoto.assets.catalog import planning, service, writes
from astrophoto.database.equipment_models import CameraPreset
from astrophoto.database.models import Asset, AssetLocation, StorageLocation
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.equipment.trains.schemas import CreateTrain
from astrophoto.app import AstroPhotoRuntime


def test_preset_collection_preserves_default_origin_and_transaction(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="P"))
        train = runtime.optical_trains.create_train(CreateTrain(name="Train", camera_id=camera["id"]))
        group, asset = str(uuid4()), str(uuid4())
        with runtime.db.session(transaction="write") as session:
            plan = planning.prepare(session, {"kind": "subframe_collection", "name": "Frames", "frame_type": "light",
                                              "equipment_train_id": train["id"]})
            assert plan["fields"]["binning"] == "1" and not plan["fields"]["binning_confirmed"]
            session.add(Asset(id=asset, name="frame.fit", size_bytes=1, mtime_ns=1))
            workspace = str(uuid4())
            session.add(StorageLocation(id=workspace, name="Workspace", root_path=str(tmp_path), canonical_root=str(tmp_path)))
            session.flush()
            session.add(AssetLocation(id=str(uuid4()), asset_id=asset, workspace_id=workspace, relative_key="frame.fit"))
            session.flush()
            service.publish(session, asset, plan, group)
        with runtime.db.session(transaction="read") as session:
            assert list(session.scalars(select(CameraPreset))) == []
        with runtime.db.session(transaction="write") as session:
            service.update_resource(session, "subframe_collection", group, {"notes": "edited"}, lambda *_: None)
        with runtime.db.session(transaction="read") as session:
            assert list(session.scalars(select(CameraPreset))) == []
        with runtime.db.session(transaction="write") as session:
            service.update_resource(session, "subframe_collection", group, {"binning": "1"}, lambda *_: None)
        with runtime.db.session(transaction="read") as session:
            preset, = list(session.scalars(select(CameraPreset)))
            assert preset.camera_id == camera["id"] and preset.binning == "1"
        with pytest.raises(RuntimeError):
            with runtime.db.session(transaction="write") as session:
                service.update_resource(session, "subframe_collection", group, {"gain": 42}, lambda *_: None)
                raise RuntimeError("rollback")
        with runtime.db.session(transaction="read") as session:
            assert len(list(session.scalars(select(CameraPreset)))) == 1
        impact = runtime.equipment.deletion_impact(camera["id"])
        runtime.equipment.delete_equipment(camera["id"], impact["token"])
        with runtime.db.session(transaction="write") as session:
            service.update_resource(session, "subframe_collection", group, {"gain": 42}, lambda *_: None)
        with runtime.db.session(transaction="read") as session:
            assert list(session.scalars(select(CameraPreset))) == []
    finally:
        runtime.close()


def test_import_image_and_master_collect_with_explicit_camera(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="P"))
        for kind, name, extra in (("image_result", "Image", {}),
                                  ("calibration_master", "Dark", {"master_type": "dark"})):
            key = str(uuid4())
            with runtime.db.session(transaction="write") as session:
                plan = planning.prepare(session, {"kind": kind, "name": name, "camera_id": camera["id"],
                                                  "gain": 10, **extra})
                session.add(Asset(id=key, name=name + ".fit", size_bytes=1, mtime_ns=1))
                session.flush()
                service.publish(session, key, plan)
        with runtime.db.session(transaction="read") as session:
            preset, = list(session.scalars(select(CameraPreset)))
            assert preset.camera_id == camera["id"] and preset.gain == 10
    finally:
        runtime.close()


def test_later_camera_binding_observes_original_binning_confirmation(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        camera = runtime.equipment.create_equipment(CreateDevice(equipment_type="camera", name="Camera", product_name="P"))
        train = runtime.optical_trains.create_train(CreateTrain(name="Train", camera_id=camera["id"]))
        default_id, confirmed_id = str(uuid4()), str(uuid4())
        with runtime.db.session(transaction="write") as session:
            for key, name, extra in ((default_id, "Default", {}), (confirmed_id, "Confirmed", {"binning": "1"})):
                plan = planning.prepare(session, {"kind": "subframe_collection", "name": name, **extra})
                writes.create_resource(session, "subframe_collection", key, plan["fields"])
        with runtime.db.session(transaction="write") as session:
            service.update_resource(session, "subframe_collection", default_id, {"equipment_train_id": train["id"]}, lambda *_: None)
        with runtime.db.session(transaction="read") as session:
            assert list(session.scalars(select(CameraPreset))) == []
        with runtime.db.session(transaction="write") as session:
            service.update_resource(session, "subframe_collection", confirmed_id, {"equipment_train_id": train["id"]}, lambda *_: None)
        with runtime.db.session(transaction="read") as session:
            preset, = list(session.scalars(select(CameraPreset)))
            assert preset.binning == "1"
    finally:
        runtime.close()
