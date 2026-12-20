"""Publish committed business change events once, in the documented order."""

from contextlib import nullcontext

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


@pytest.mark.parametrize("rollback", [False, True], ids=["commit", "rollback"])
def test_mixed_transaction_publishes_after_commit_then_notifies(runtime, events, rollback):
    runtime.db.on_library_changed = lambda: events.append(("notification", None, {}))
    with pytest.raises(RuntimeError, match="forced rollback") if rollback else nullcontext():
        with runtime.db.session(transaction="write") as session:
            session.add(Asset(id="A-1", name="a.fit", size_bytes=1, mtime_ns=1))
            session.flush()
            change_log.queue(session, "project.change", "save_project", outcome="succeeded",
                             attrs={"action": "create", "entity_type": "project", "entity_id": "P-1"})
            change_log.stage(session, "asset.change", "collect_output", action="create", entity_type="asset",
                             entity_id="A-1", after={"name": "a.fit"})
            device = dict.fromkeys(EQUIPMENT_LOG_FIELDS["device"])
            device.update(id="D-1", name="Camera", equipment_type="camera", product_name="Model")
            change_log.stage_equipment(session, "device", "create", after=device)
            assert events == []
            if rollback:
                raise RuntimeError("forced rollback")

    with runtime.db.session(transaction="read") as session:
        assert (session.get(Asset, "A-1") is None) == rollback
    expected = [] if rollback else ["equipment.change", "project.change", "asset.change", "notification"]
    assert [event for event, _, _ in events] == expected


def test_one_asset_write_publishes_exactly_one_event(runtime, events):
    asset_id = "A-1"
    with runtime.db.session(transaction="write") as session:
        session.add(Asset(id=asset_id, name="a.fit", size_bytes=1, mtime_ns=1))
        change_log.stage(session, "asset.change", "collect_output", action="create", entity_type="asset",
                         entity_id=asset_id, after={"name": "a.fit"})

    assert [event for event, _, _ in events] == ["asset.change"]
    assert events[0][2]["attrs"]["after"] == {"name": "a.fit"}
