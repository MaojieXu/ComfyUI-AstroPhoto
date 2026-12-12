"""Publish committed business change events once, in the documented order."""

import pytest

from astrophoto import change_log
from astrophoto.app import AstroPhotoRuntime
from astrophoto.database.models import Asset
from astrophoto.system.log_events import EQUIPMENT_LOG_FIELDS


@pytest.fixture
def runtime(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        yield runtime
    finally:
        runtime.close()


@pytest.fixture
def events(monkeypatch):
    captured = []
    original = change_log.runlog.record

    def record(event, phase, **kwargs):
        if str(event).endswith(".change"):
            captured.append((event, phase, kwargs))
        return original(event, phase, **kwargs)

    monkeypatch.setattr(change_log.runlog, "record", record)
    return captured


def test_equipment_changes_are_published_before_asset_events(runtime, events):
    with runtime.db.session(transaction="write") as session:
        change_log.stage(session, "asset.change", "update_asset", action="update", entity_type="asset",
                         entity_id="A-1", before={"name": "a.fit"}, after={"name": "b.fit"})
        device = {key: None for key in EQUIPMENT_LOG_FIELDS["device"]}
        device.update(id="D-1", name="Camera", equipment_type="camera", product_name="Model", notes="note")
        change_log.stage_equipment(session, "device", "create", after=device)

    assert [event for event, _, _ in events] == ["equipment.change", "asset.change"]
    equipment = events[0][2]
    assert events[0][1] == "finished"
    assert (equipment["stage"], equipment["source"], equipment["outcome"]) == (
        "commit_equipment_change", "host.storage", "succeeded")
    attrs = equipment["attrs"]
    assert attrs["action"] == "create" and attrs["entity_type"] == "device"
    assert attrs["equipment_type"] == "camera" and attrs["entity_id"] == "D-1"
    assert attrs["after"]["name"] == "Camera" and attrs["after"]["product_name"] == "Model"
    assert attrs["redacted_fields"] == ["notes"]
    asset = events[1][2]
    assert (asset["stage"], asset["source"], asset["outcome"]) == ("update_asset", "host.storage", "succeeded")
    assert asset["attrs"]["before"] == {"name": "a.fit"} and asset["attrs"]["after"] == {"name": "b.fit"}


def test_a_rolled_back_transaction_publishes_nothing(runtime, events):
    with pytest.raises(RuntimeError):
        with runtime.db.session(transaction="write") as session:
            change_log.queue(session, "project.change", "save_project", outcome="succeeded",
                             attrs={"action": "create", "entity_type": "project", "entity_id": "P-1"})
            raise RuntimeError("rollback")

    assert events == []


def test_one_asset_write_publishes_exactly_one_event(runtime, events):
    asset_id = "A-1"
    with runtime.db.session(transaction="write") as session:
        session.add(Asset(id=asset_id, name="a.fit", size_bytes=1, mtime_ns=1))
        change_log.stage(session, "asset.change", "collect_output", action="create", entity_type="asset",
                         entity_id=asset_id, after={"name": "a.fit"})

    assert [event for event, _, _ in events] == ["asset.change"]
    assert events[0][2]["attrs"]["after"] == {"name": "a.fit"}
