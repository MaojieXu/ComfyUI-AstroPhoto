"""Every asset carries the same server-assigned creation and update timestamps."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from astrophoto.app import AstroPhotoRuntime
from astrophoto.assets.catalog import service as catalog_service
from astrophoto.assets.library import queries as library_queries
from astrophoto.assets.library import writes as library_writes
from astrophoto.assets.projects import writes as project_writes
from astrophoto.database.catalog_models import CalibrationMaster, ImageResult, Video
from astrophoto.database.models import Asset


def catalog_time(value):
    stamp = datetime.fromisoformat(value)
    assert stamp.tzinfo == UTC
    return stamp


@pytest.fixture
def runtime(tmp_path):
    service = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        yield service
    finally:
        service.close()


def add_video(runtime, *, name="clip"):
    ident = str(uuid4())
    workspace = runtime.initial_workspace_id
    root = runtime.workspaces.require(workspace)
    path = root / "objects/videos" / name / "clip.mp4"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"video")
    with runtime.db.session(transaction="write") as session:
        record = library_writes.insert_asset(session, ident, "clip.mp4", 5, path.stat().st_mtime_ns)
        library_writes.insert_location(session, ident, workspace_id=workspace, relative_key=f"objects/videos/{name}/clip.mp4")
        stamp = record.updated_at_utc
        session.add(Video(id=ident, name=name, created_at_utc=stamp, updated_at_utc=stamp))
        catalog_service.writes.touch_dates(session, ident, created=True)
    return ident


def stored(runtime, asset_id):
    with runtime.db.session(transaction="read") as session:
        return session.get(Asset, asset_id)


def test_registered_asset_has_canonical_creation_and_update(tmp_path):
    runtime = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    try:
        ident = str(uuid4())
        root = runtime.workspaces.require(runtime.initial_workspace_id)
        path = root / "objects/images/frame/frame.fit"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"frame")
        with runtime.db.session(transaction="write") as session:
            record = library_writes.insert_asset(session, ident, "frame.fit", 5, path.stat().st_mtime_ns)
            library_writes.insert_location(session, ident, workspace_id=runtime.initial_workspace_id,
                                           relative_key="objects/images/frame/frame.fit")
            session.flush()
            values = (record.created_at_utc, record.updated_at_utc)
        created, updated = (catalog_time(value) for value in values)
        assert created == updated
        assert abs((datetime.now(UTC) - created).total_seconds()) < 60
    finally:
        runtime.close()


def test_catalog_edit_updates_asset_but_keeps_its_creation(runtime):
    ident = add_video(runtime)
    before = stored(runtime, ident)
    created = before.created_at_utc
    with runtime.db.session(transaction="write") as session:
        catalog_service.update_resource(session, "video", ident, {"notes": "changed"}, lambda *_args: None)
    after = stored(runtime, ident)
    assert after.created_at_utc == created
    assert catalog_time(after.updated_at_utc) > catalog_time(before.updated_at_utc)


def test_attribute_change_updates_asset_timestamp(runtime):
    ident = add_video(runtime)
    before = stored(runtime, ident).updated_at_utc
    with runtime.db.session(transaction="write") as session:
        library_writes.set_attributes(session, ident, None, {"role": "processed"})
    assert catalog_time(stored(runtime, ident).updated_at_utc) > catalog_time(before)


def test_project_reference_does_not_change_asset_timestamps(runtime):
    ident = add_video(runtime)
    before = stored(runtime, ident)
    with runtime.db.session(transaction="write") as session:
        project = project_writes.save_project(session, None, "Project", "project", None, before.updated_at_utc)
        project_writes.save_node(session, None, project.id, None, "video", ident, "clip", "clip")
    after = stored(runtime, ident)
    assert (after.created_at_utc, after.updated_at_utc) == (before.created_at_utc, before.updated_at_utc)


@pytest.mark.parametrize("model", [Video, ImageResult, CalibrationMaster])
def test_typed_catalog_rows_receive_timestamps_from_the_schema(runtime, model, monkeypatch):
    from datetime import timedelta
    from itertools import count
    from astrophoto.core import clock

    # Ensure consecutive clock reads never coincide, even on coarse host clocks.
    ticks = count()

    class AdvancingClock:
        @staticmethod
        def now(zone):
            return datetime(2026, 1, 1, tzinfo=zone) + timedelta(microseconds=next(ticks))

    monkeypatch.setattr(clock, "datetime", AdvancingClock)
    ident = str(uuid4())
    values = {"name": "row"}
    if model is CalibrationMaster:
        values["type"] = "dark"
    with runtime.db.session(transaction="write") as session:
        session.add(Asset(id=ident, name="row.fit", size_bytes=1, mtime_ns=0))
        session.flush()
        session.add(model(id=ident, **values))
    with runtime.db.session(transaction="read") as session:
        for kind in (model, Asset):
            row = session.get(kind, ident)
            assert catalog_time(row.created_at_utc) == catalog_time(row.updated_at_utc)


def test_asset_projection_and_wire_contract_expose_timestamps(runtime):
    from astrophoto.assets.library.schemas import AssetRecord

    ident = add_video(runtime)
    with runtime.db.session(transaction="read") as session:
        data, _placement = library_queries.asset_data(session, session.get(Asset, ident))
    assert data["created_at_utc"] and data["updated_at_utc"]
    assert AssetRecord.model_validate({
        **data, "available": True, "reason": None,
    }).created_at_utc == data["created_at_utc"]


def test_asset_timestamp_format_is_canonical(runtime):
    ident = add_video(runtime)
    value = stored(runtime, ident).created_at_utc
    assert datetime.fromisoformat(value).isoformat() == value
