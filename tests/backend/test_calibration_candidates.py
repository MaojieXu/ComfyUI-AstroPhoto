from uuid import uuid4

from sqlalchemy import func, select

from astrophoto.assets.catalog import service
from astrophoto.assets.catalog.schemas import CalibrationCandidates
from astrophoto.assets.catalog.writes import reserve_name, touch_dates
from astrophoto.database.catalog_models import CalibrationMaster, SubframeCollection
from astrophoto.database.models import Asset, AssetLocation, StorageLocation
from astrophoto.equipment.devices.schemas import CreateDevice
from astrophoto.app import AstroPhotoRuntime


def test_import_candidates_use_shared_rules_without_writes(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    dark, bias, flat, collection, workspace = (str(uuid4()) for _ in range(5))
    try:
        camera_id = runtime.equipment.create_equipment(CreateDevice(
            name="Camera", equipment_type="camera", product_name="Model"))["id"]
        with runtime.db.session(transaction="write") as session:
            from astrophoto.assets.catalog.queries import camera_binding

            _, snapshot = camera_binding(session, camera_id)
            session.add(StorageLocation(id=workspace, name="Workspace", root_path=str(tmp_path), canonical_root=str(tmp_path)))
            for key, kind in ((dark, "dark"), (bias, "bias"), (flat, "flat")):
                session.add(Asset(id=key, name=key + ".fit", size_bytes=1, mtime_ns=1))
                session.flush()
                session.add(AssetLocation(id=str(uuid4()), asset_id=key, workspace_id=workspace, relative_key=key + ".fit"))
                session.add(CalibrationMaster(id=key, name=kind, type=kind, temperature_c=-9,
                                              camera_id=camera_id, camera_snapshot=snapshot,
                                              bias_calibration_state="calibrated", created_at_utc="now", updated_at_utc="now"))
                reserve_name(session, kind, key)
                touch_dates(session, key, created=True)
            session.add(SubframeCollection(id=collection, name="Frames", frame_type="dark", calibration_state="unknown",
                                           camera_id=camera_id, camera_snapshot=snapshot,
                                           temperature_c=-10, binning="1", created_at_utc="now", updated_at_utc="now"))
            reserve_name(session, "Frames", collection)
            touch_dates(session, collection, created=True)
        body = CalibrationCandidates.model_validate({"frame_type": "dark", "temperature_c": -10, "camera_id": camera_id})
        response = service.import_calibration_candidates(runtime, body.model_dump(exclude_unset=True), {})
        assert response["total"] == 1 and response["items"][0]["id"] == bias
        saved = service.list_resources(runtime, "calibration_master", {"collection": collection})
        assert response["items"][0]["comparison"] == saved["items"][0]["comparison"]
        assert response["items"][0]["comparison"]["temperature_c"]["status"] == "match"
        body = CalibrationCandidates.model_validate({"frame_type": "light", "selected_master_ids": [bias], "camera_id": camera_id})
        response = service.import_calibration_candidates(runtime, body.model_dump(exclude_unset=True), {})
        named = service.import_calibration_candidates(
            runtime, {"frame_type": "light", "selected_master_names": ["bias"], "camera": "Camera"}, {})
        assert named == response
        by_name = service.list_resources(runtime, "calibration_master", {"collection_name": "Frames", "expected_collection_id": collection})
        assert by_name["collection_id"] == collection and by_name["items"][0]["id"] == bias
        candidate = next(item for item in response["items"] if item["id"] == dark)
        assert "possible_duplicate_bias" in candidate["warnings"]
        assert len(service.import_calibration_candidates(runtime, {"frame_type": "bias"}, {})["items"]) == 0
        with runtime.db.session(transaction="read") as session:
            assert session.scalar(select(func.count()).select_from(SubframeCollection)) == 1
            assert session.scalar(select(func.count()).select_from(CalibrationMaster)) == 3
    finally:
        runtime.close()
