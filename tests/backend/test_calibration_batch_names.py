from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from astrophoto.assets.catalog import service, writes
from astrophoto.assets.catalog.schemas import BatchBinding, BatchBindingResult
from astrophoto.database.catalog_models import CalibrationBinding, CalibrationMaster, SubframeCollection
from astrophoto.database.models import Asset
from astrophoto.app import AstroPhotoRuntime


def test_name_selectors_validate_and_return_per_item_results(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    first, second, replacement, master = (str(uuid4()) for _ in range(4))
    try:
        with runtime.db.session(transaction="write") as session:
            for key, name in ((first, "Lights"), (second, "Other"), (replacement, "Third")):
                writes.create_resource(session, "subframe_collection", key,
                                       {"name": name, "frame_type": "light", "calibration_state": "unknown", "camera_snapshot": {"id": "camera-a"}})
            session.add(Asset(id=master, name="dark.fit", size_bytes=1, mtime_ns=1))
            session.flush()
            session.add(CalibrationMaster(id=master, name="Dark", type="dark", camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
            writes.reserve_name(session, "Dark", master)
        body = BatchBinding.model_validate({"collection_names": ["Lights", "Missing", "Third"], "master_id": master,
                                            "action": "bind", "preview": True})
        preview = service.batch_bindings(runtime, body.collection_ids, body.master_id, body.action,
                                         preview=True, collection_names=body.collection_names)
        BatchBindingResult.model_validate(preview)
        assert preview["items"][1] == {"collection_id": None, "collection_name": "Missing",
                                       "error": "LIBRARY_RECORD_NOT_FOUND", "stage": "resolve_record",
                                       "reason_code": "lookup_missing"}
        tokens = {item["collection_name"]: item["confirmation_token"] for item in preview["items"] if "confirmation_token" in item}
        with runtime.db.session(transaction="write") as session:
            writes.reserve_name(session, "Renamed", first)
            session.get(SubframeCollection, first).name = "Renamed"
            writes.reserve_name(session, "Lights", second)
            session.get(SubframeCollection, second).name = "Lights"
        result = service.batch_bindings(runtime, None, master, "bind", preview=False,
                                        collection_names=body.collection_names, confirmation_tokens=tokens)
        assert result["items"][0]["collection_id"] == second
        assert result["items"][0]["error"] == "REVISION_CONFLICT"
        assert result["items"][1]["error"] == "LIBRARY_RECORD_NOT_FOUND"
        assert result["items"][2]["collection_id"] == replacement
        assert "error" not in result["items"][2]
        with runtime.db.session(transaction="read") as session:
            assert list(session.scalars(select(CalibrationBinding.collection_id))) == [replacement]
        unlink = service.batch_bindings(runtime, None, master, "unbind", preview=True, collection_names=["Third"])
        receipt = service.batch_bindings(runtime, None, master, "unbind", preview=False, collection_names=["Third"],
                                         confirmation_tokens={"Third": unlink["items"][0]["confirmation_token"]})
        assert receipt["items"][0]["bound"]
        for bad in ({}, {"collection_ids": [first], "collection_names": ["Lights"]},
                    {"collection_names": ["Lights", " lights "]}, {"collection_ids": []}):
            with pytest.raises(ValidationError):
                BatchBinding.model_validate({"master_id": master, "action": "bind", **bad})
    finally:
        runtime.close()


def test_confirmation_token_is_scoped_to_data_instance(tmp_path):
    first = AstroPhotoRuntime.initialize(tmp_path / "first", {})
    second = AstroPhotoRuntime.initialize(tmp_path / "second", {})
    collection, master = str(uuid4()), str(uuid4())
    try:
        for runtime in (first, second):
            with runtime.db.session(transaction="write") as session:
                writes.create_resource(session, "subframe_collection", collection,
                                       {"name": "Lights", "frame_type": "light", "calibration_state": "unknown", "camera_snapshot": {"id": "camera-a"}})
                session.add(Asset(id=master, name="dark.fit", size_bytes=1, mtime_ns=1))
                session.flush()
                session.add(CalibrationMaster(id=master, name="Dark", type="dark", camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
        preview = service.batch_bindings(first, None, master, "bind", preview=True, collection_names=["Lights"])
        token = preview["items"][0]["confirmation_token"]
        result = service.batch_bindings(second, None, master, "bind", preview=False, collection_names=["Lights"],
                                        confirmation_tokens={"Lights": token})
        assert result["items"][0]["error"] == "REVISION_CONFLICT"
    finally:
        first.close()
        second.close()


def test_named_single_and_batch_detect_master_name_retarget(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    collection, original, replacement, bias = (str(uuid4()) for _ in range(4))
    try:
        with runtime.db.session(transaction="write") as session:
            writes.create_resource(session, "subframe_collection", collection,
                                   {"name": "Lights", "frame_type": "light", "calibration_state": "unknown", "camera_snapshot": {"id": "camera-a"}})
            for key, name, kind in ((original, "Dark", "dark"), (replacement, "New", "dark"), (bias, "Bias", "bias")):
                session.add(Asset(id=key, name=name + ".fit", size_bytes=1, mtime_ns=1))
                session.flush()
                session.add(CalibrationMaster(id=key, name=name, type=kind, camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
                writes.reserve_name(session, name, key)
        preview = service.named_binding(runtime, "Lights", ["Dark", "Bias"], preview=True)
        assert preview["collection_id"] == collection and len(preview["items"]) == 2
        with runtime.db.session(transaction="write") as session:
            writes.reserve_name(session, "Old", original)
            session.get(CalibrationMaster, original).name = "Old"
            writes.reserve_name(session, "Dark", replacement)
            session.get(CalibrationMaster, replacement).name = "Dark"
        from astrophoto.core.errors import StorageError
        with pytest.raises(StorageError, match="REVISION_CONFLICT"):
            service.named_binding(runtime, "Lights", ["Dark", "Bias"], preview=False,
                                  confirmation_token=preview["confirmation_token"])
        batch_preview = service.batch_bindings(runtime, None, None, "bind", preview=True,
                                               collection_names=["Lights"], master_name="Dark")
        token = batch_preview["items"][0]["confirmation_token"]
        result = service.batch_bindings(runtime, None, None, "bind", preview=False, collection_names=["Lights"],
                                        master_name="Dark", confirmation_tokens={"Lights": token})
        assert result["items"][0]["comparison"]["id"] == replacement
    finally:
        runtime.close()
