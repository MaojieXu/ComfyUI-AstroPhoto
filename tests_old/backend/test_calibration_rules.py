from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from astrophoto.assets.catalog.rules import binding_types, comparison
from astrophoto.core.errors import FailureEvidence, StorageError
from astrophoto.assets.catalog.service import assign_masters, batch_bindings, finish_bindings
from astrophoto.database.catalog_models import CalibrationBinding, CalibrationMaster, SubframeCollection
from astrophoto.database.models import Asset
from astrophoto.assets.catalog.writes import touch_dates
from astrophoto.app import AstroPhotoRuntime


def test_matching_uses_historical_members_and_temperature_tolerance():
    camera, optic, filter_id = (str(uuid4()) for _ in range(3))
    snap = {"camera_id": camera, "components": [{"id": camera}, {"id": optic}]}
    fields = {"frame_type": "light", "equipment_snapshot": snap, "filter_state": "selected",
              "filter_id": filter_id, "filter_snapshot": {"id": filter_id}, "temperature_c": -10,
              "iso": None, "gain": 10, "offset": 1, "binning": "1", "readout_mode": "a",
              "exposure_seconds": 30}
    master = SimpleNamespace(type="flat", camera_id=None, camera_snapshot={"id": camera},
                             equipment_snapshot=snap, filter_state="unknown", filter_id=None,
                             filter_snapshot={"id": filter_id}, temperature_c=-9, iso=None, gain=10,
                             offset=1, binning="1", readout_mode="a", exposure_seconds=3)
    result = comparison(fields, master)
    assert result["camera_id"]["status"] == result["optical_members"]["status"] == "match"
    assert result["filter"]["status"] == result["temperature_c"]["status"] == "match"
    assert "exposure_seconds" not in result
    assert result["dimensions"]["status"] == result["channels"]["status"] == "unknown"
    master.temperature_c = -8.99
    master.equipment_snapshot = {"camera_id": camera, "components": [{"id": camera}]}
    assert comparison(fields, master)["temperature_c"]["status"] == "difference"
    assert comparison(fields, master)["optical_members"]["status"] == "difference"
    master.temperature_c = None
    assert comparison(fields, master)["temperature_c"]["status"] == "unknown"


def test_allowed_types():
    assert binding_types("light") == {"dark", "flat", "bias"}
    assert binding_types("flat") == {"dark_flat", "bias"}
    assert binding_types("dark") == binding_types("dark_flat") == {"bias"}
    assert binding_types("bias") == set()


def test_binding_confirmation_failures_record_the_observed_stage(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    group, master = (str(uuid4()) for _ in range(2))
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(SubframeCollection(id=group, name=group, frame_type="light", calibration_state="unknown",
                                           camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
            touch_dates(session, group, created=True)
            session.add(Asset(id=master, name=master, size_bytes=1, mtime_ns=1))
            session.flush()
            session.add(CalibrationMaster(id=master, name=master, type="dark",
                                          camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
        with runtime.db.session(transaction="write") as session:
            with pytest.raises(StorageError) as missing:
                assign_masters(session, group, [master])
            assert missing.value.diagnostic == FailureEvidence("verify_binding_confirmation", "validate_input")
            with pytest.raises(StorageError) as changed:
                assign_masters(session, group, [master], confirmation_token="stale")
            assert changed.value.diagnostic == FailureEvidence("verify_binding_confirmation", "revision_mismatch")
    finally:
        runtime.close()


def test_replacement_batch_partial_failure_and_unbind(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    ids = [str(uuid4()) for _ in range(5)]
    group, invalid, old, new, bias = ids
    try:
        with runtime.db.session(transaction="write") as session:
            for key, frame in ((group, "light"), (invalid, "bias")):
                session.add(SubframeCollection(id=key, name=key, frame_type=frame, calibration_state="unknown",
                                               camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
                touch_dates(session, key, created=True)
            for key, kind in ((old, "dark"), (new, "dark"), (bias, "bias")):
                session.add(Asset(id=key, name=key, size_bytes=1, mtime_ns=1))
                session.flush()
                session.add(CalibrationMaster(id=key, name=key, type=kind,
                                              camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
        with runtime.db.session(transaction="write") as session:
            token = assign_masters(session, group, [old], preview=True)["confirmation_token"]
            assign_masters(session, group, [old], confirmation_token=token)
        preview = batch_bindings(runtime, [group, invalid], new, "bind", preview=True)
        assert preview["items"][0]["comparison"]["previous_master_id"] == old
        assert preview["items"][1]["error"] == "INVALID_CALIBRATION_MASTER"
        result = batch_bindings(runtime, [group, invalid], new, "bind", preview=False,
                                confirmation_tokens={group: preview["items"][0]["confirmation_token"]})
        assert result["items"][1]["error"] == "INVALID_REQUEST"
        with runtime.db.session(transaction="read") as session:
            assert list(session.scalars(select(CalibrationBinding.master_id))) == [new]
        result = batch_bindings(runtime, [group], bias, "bind", preview=True)
        assert "check_bias_exposure" in result["items"][0]["comparison"]["warnings"]
        unlink_preview = batch_bindings(runtime, [group], new, "unbind", preview=True)["items"][0]
        assert batch_bindings(runtime, [group], new, "unbind", preview=False,
                              confirmation_tokens={group: unlink_preview["confirmation_token"]})["items"][0]["bound"]
        with runtime.db.session(transaction="read") as session:
            assert list(session.scalars(select(CalibrationBinding))) == []
    finally:
        runtime.close()


def test_confirmation_detects_intervening_binding_and_batch_partial_failure(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    first, second, old, new = (str(uuid4()) for _ in range(4))
    try:
        with runtime.db.session(transaction="write") as session:
            for key in (first, second):
                session.add(SubframeCollection(id=key, name=key, frame_type="light", calibration_state="unknown",
                                               camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
                touch_dates(session, key, created=True)
            for key in (old, new):
                session.add(Asset(id=key, name=key, size_bytes=1, mtime_ns=1))
                session.flush()
                session.add(CalibrationMaster(id=key, name=key, type="dark",
                                              camera_snapshot={"id": "camera-a"}, created_at_utc="now", updated_at_utc="now"))
        preview = batch_bindings(runtime, [first, second], new, "bind", preview=True)
        tokens = {item["collection_id"]: item["confirmation_token"] for item in preview["items"]}
        with runtime.db.session(transaction="write") as session:
            with pytest.raises(StorageError, match="INVALID_REQUEST"):
                assign_masters(session, first, [new])
            old_token = assign_masters(session, first, [old], preview=True)["confirmation_token"]
            assign_masters(session, first, [old], confirmation_token=old_token)
        with runtime.db.session(transaction="write") as session:
            stale_collection = session.get(SubframeCollection, first)
            error = finish_bindings(session, stale_collection, {"master_ids": [new], "master_identities": {
                new: {"purpose": "dark", "device": "camera-a"}}})
            assert error["code"] == "REVISION_CONFLICT"
            with pytest.raises(StorageError, match="REVISION_CONFLICT"):
                assign_masters(session, first, [new], confirmation_token=tokens[first])
        missing = batch_bindings(runtime, [second], new, "bind", preview=False)
        assert missing["items"][0]["error"] == "INVALID_REQUEST"
        result = batch_bindings(runtime, [first, second], new, "bind", preview=False, confirmation_tokens=tokens)
        assert result["items"][0]["error"] == "REVISION_CONFLICT"
        assert result["items"][1].get("error") is None
        with runtime.db.session(transaction="read") as session:
            bindings = set(session.execute(select(CalibrationBinding.collection_id, CalibrationBinding.master_id)))
            assert bindings == {(first, old), (second, new)}
        stale = batch_bindings(runtime, [second], new, "unbind", preview=True)["items"][0]["confirmation_token"]
        with runtime.db.session(transaction="write") as session:
            session.get(SubframeCollection, second).revision += 1
        result = batch_bindings(runtime, [second], new, "unbind", preview=False,
                                confirmation_tokens={second: stale})
        assert result["items"][0]["error"] == "REVISION_CONFLICT"
    finally:
        runtime.close()
