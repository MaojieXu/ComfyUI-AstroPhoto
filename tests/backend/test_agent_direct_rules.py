from uuid import uuid4

import pytest
from sqlalchemy import event, select

from astrophoto.database.catalog_models import Project, ProjectNode, SubframeCollection
from astrophoto.core.errors import StorageError
from astrophoto.database.models import Asset
from astrophoto.storage.runtime import StorageRuntime
from astrophoto.assets import projects


def test_import_alias_write_failure_rolls_back_operation(tmp_path):
    from astrophoto.database.library_models import LibraryRecord
    from astrophoto.database.models import StorageOperation

    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    def fail_alias(_mapper, _connection, row):
        if row.kind == "catalog_task":
            raise RuntimeError("injected alias write failure")

    event.listen(LibraryRecord, "before_insert", fail_alias)
    try:
        with pytest.raises(RuntimeError, match="alias write failure"):
            runtime.operations.create("import", "key", {}, {}, short_task=True)
        with runtime.db.session(transaction="read") as session:
            assert session.scalars(select(StorageOperation)).all() == []
            assert session.scalars(select(LibraryRecord).where(LibraryRecord.kind == "catalog_task")).all() == []
    finally:
        event.remove(LibraryRecord, "before_insert", fail_alias)
        runtime.close()


@pytest.mark.parametrize(('plan', 'payload', 'expected'), [
    ({}, {'catalog': {'name': 'test'}}, 'RECOVERY_REQUIRED'),
    ({'catalog': None}, {'catalog': {'name': 'test'}}, 'RECOVERY_REQUIRED'),
    ({'catalog': None}, {'sources': ['image.fit']}, 'OPERATION_NOT_FOUND'),
])
def test_agent_import_status_distinguishes_missing_plan_data(plan, payload, expected):
    from types import SimpleNamespace
    from astrophoto.api.library import catalog_import_status

    operation_id = str(uuid4())
    operation = SimpleNamespace(plan=plan, request=payload)
    service = SimpleNamespace(operations=SimpleNamespace(get=lambda *_args: operation))
    request = SimpleNamespace(headers={'X-AstroPhoto-Agent': '1'}, match_info={'id': operation_id})
    with pytest.raises(StorageError) as error:
        catalog_import_status(service, None, request, None)
    assert error.value.code == expected


def test_ordinary_master_missing_and_null_purpose_currently_share_import_semantics():
    from astrophoto.assets.catalog import import_attributes, prepare

    config = {"kind": "image_result", "asset_type": "master_frame", "name": "Master"}
    omitted = prepare(None, config)
    explicit_null = prepare(None, {**config, "master_type": None})
    assert omitted == explicit_null
    assert import_attributes(omitted) == {"role": "master_frame"}


def test_missing_historical_camera_is_not_replaced_with_current_device():
    from types import SimpleNamespace
    from astrophoto.assets.catalog import inherited_camera_binding

    camera_id = str(uuid4())
    session = SimpleNamespace(get=lambda *_args: pytest.fail('must reject incomplete snapshot before lookup'))
    with pytest.raises(StorageError) as error:
        inherited_camera_binding(session, {'camera_id': camera_id, 'components': []})
    assert error.value.code == 'RECOVERY_REQUIRED'
    assert inherited_camera_binding(session, None) == (None, None)
    session = SimpleNamespace(get=lambda *_args: None)
    with pytest.raises(StorageError) as error:
        inherited_camera_binding(session, {'camera_id': camera_id,
                                           'components': [{'id': camera_id, 'equipment_type': 'filter'}]})
    assert error.value.code == 'RECOVERY_REQUIRED'


def test_filter_comparison_requires_historical_snapshot_for_selected_filter():
    from astrophoto.assets.catalog import capture_filter

    filter_id = str(uuid4())
    with pytest.raises(StorageError) as error:
        capture_filter('selected', filter_id, None)
    assert error.value.code == 'RECOVERY_REQUIRED'
    assert capture_filter('unknown', None, {'id': filter_id}) == filter_id
    assert capture_filter('unknown', None, None) == 'unknown'


def test_calibration_comparison_rejects_missing_camera_snapshot():
    from types import SimpleNamespace
    from astrophoto.assets.catalog import comparison

    master = SimpleNamespace(type='dark', camera_id=str(uuid4()), camera_snapshot=None)
    with pytest.raises(StorageError) as error:
        comparison({'frame_type': 'light', 'equipment_snapshot': None}, master)
    assert error.value.code == 'RECOVERY_REQUIRED'
    master.camera_id = None
    with pytest.raises(StorageError) as error:
        comparison({'frame_type': 'light', 'equipment_snapshot': {}}, master)
    assert error.value.code == 'RECOVERY_REQUIRED'


@pytest.mark.parametrize('source', ['', False, 0, [], {}])
def test_ordinary_master_does_not_treat_invalid_source_as_missing(source):
    from types import SimpleNamespace
    from astrophoto.assets.catalog import prepare

    config = {'kind': 'image_result', 'asset_type': 'master_frame', 'name': 'Master', 'source_collection_id': source}
    with pytest.raises(StorageError) as error:
        prepare(SimpleNamespace(get=lambda *_args: pytest.fail('invalid ID reached database')), config)
    assert error.value.code == 'INVALID_REQUEST'


@pytest.mark.parametrize("kind,data", [
    ("catalog_dates", {}),
    ("catalog_dates", {"updated_at_utc": "now"}),
    ("catalog_dates", {"updated_at_utc": None}),
    ("catalog_dates", {"updated_at_utc": "now", "id": "other"}),
    ("other", {"updated_at_utc": "now"}),
    ("catalog_dates", {"created_at_utc": "bad", "updated_at_utc": "2026-01-01T00:00:00+00:00"}),
    ("catalog_dates", {"created_at_utc": "2026-01-01T00:00:00+01:00", "updated_at_utc": "2026-01-01T00:00:00+00:00"}),
    ("catalog_dates", {"created_at_utc": "2026-01-01T00:00:00Z", "updated_at_utc": "2026-01-01T00:00:00+00:00"}),
])
def test_catalog_dates_rejects_invalid_persistent_records(kind, data):
    from types import SimpleNamespace
    from astrophoto.assets.catalog import date_fields

    with pytest.raises(StorageError) as error:
        date_fields(SimpleNamespace(kind=kind, data=data))
    assert error.value.code == "RECOVERY_REQUIRED"


def test_catalog_date_cleanup_removes_only_requested_records(tmp_path):
    from astrophoto.assets.catalog import forget_dates
    from astrophoto.database.library_models import LibraryRecord

    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        with runtime.db.session(transaction="write") as session:
            for key in ("first", "second", "keep"):
                session.add(LibraryRecord(id="catalog_dates_" + key, kind="catalog_dates",
                                          data={"updated_at_utc": "2026-01-01T00:00:00+00:00"}))
        with runtime.db.session(transaction="write") as session:
            forget_dates(session, ["first", "second"])
        with runtime.db.session() as session:
            assert session.get(LibraryRecord, "catalog_dates_first") is None
            assert session.get(LibraryRecord, "catalog_dates_second") is None
            assert session.get(LibraryRecord, "catalog_dates_keep") is not None
    finally:
        runtime.close()


@pytest.mark.parametrize("data", [{}, {"operation_id": "bad"},
                                  {"operation_id": "12345678-1234-4123-8123-123456789abc"}])
def test_import_alias_corruption_is_not_a_different_task(tmp_path, data):
    from astrophoto.database.library_models import LibraryRecord

    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(LibraryRecord(id="IMP-ABCDEF12", kind="catalog_task", data=data))
        with pytest.raises(StorageError) as error:
            runtime.operations.resolve_catalog_task("IMP-ABCDEF12")
        assert error.value.code == "RECOVERY_REQUIRED"
        with pytest.raises(StorageError, match="OPERATION_NOT_FOUND"):
            runtime.operations.resolve_catalog_task("IMP-00000000")
    finally:
        runtime.close()


def test_import_alias_with_missing_operation_requires_recovery(tmp_path):
    from astrophoto.database.library_models import LibraryRecord

    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(LibraryRecord(id="IMP-12345678", kind="catalog_task",
                                      data={"operation_id": "12345678-1234-4123-8123-123456789abc"}))
        with pytest.raises(StorageError) as error:
            runtime.operations.resolve_catalog_task("IMP-12345678")
        assert error.value.code == "RECOVERY_REQUIRED"
    finally:
        runtime.close()


def test_idempotent_import_with_missing_alias_requires_recovery(tmp_path):
    from astrophoto.database.library_models import LibraryRecord

    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        payload = {"idempotency_key": "existing-import"}
        operation = runtime.operations.create("import", payload["idempotency_key"], payload, {}, short_task=True)
        runtime.operations.advance(operation.id, phase="failed")
        task = "IMP-" + operation.id.replace("-", "")[:8].upper()
        with runtime.db.session(transaction="write") as session:
            session.delete(session.get(LibraryRecord, task))
        with pytest.raises(StorageError) as error:
            runtime.imports.import_assets(payload, short_task=True)
        assert error.value.code == "RECOVERY_REQUIRED"
    finally:
        runtime.close()


def test_deleting_equipment_unlinks_group_and_preserves_other_members(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        camera = runtime.equipment.create_equipment({"equipment_type": "camera", "name": "Camera", "product_name": "P"})
        optics = runtime.equipment.create_equipment({"equipment_type": "primary_optics", "name": "Lens", "product_name": "P"})
        group = runtime.optical_trains.create_train({"name": "Group", "camera_id": camera["id"], "primary_optics_id": optics["id"]})
        runtime.equipment.delete_unused_equipment(camera["id"])
        result = runtime.optical_trains.get_train(group["id"])
        assert result["camera_id"] is None
        assert result["primary_optics_id"] == optics["id"]
    finally:
        runtime.operations.pool.shutdown(wait=True)


def test_successive_equipment_updates_preserve_other_fields(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        device = runtime.equipment.create_equipment({"equipment_type": "camera", "name": "Original", "product_name": "P"})
        runtime.equipment.update_equipment(device["id"], {"name": "Renamed"})
        result = runtime.equipment.update_equipment(device["id"], {"notes": "Updated"})
        assert result["name"] == "Renamed"
        assert result["notes"] == "Updated"
    finally:
        runtime.operations.pool.shutdown(wait=True)


def test_project_delete_removes_tree_without_deleting_asset(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        asset_id = str(uuid4())
        project_id = str(uuid4())
        with runtime.db.session(transaction="write") as session:
            session.add(Asset(id=asset_id, name="original.fit", size_bytes=8, mtime_ns=0))
            session.add(Project(id=project_id, name="Project", name_key="project", created_at_utc="now", updated_at_utc="now"))
            session.flush()
            session.add(ProjectNode(id=str(uuid4()), project_id=project_id, name="original", name_key="original", kind="image_result", resource_id=asset_id))
        with runtime.db.session(transaction="write") as session:
            result = projects.remove(session, session.get(Project, project_id))
            assert result["deleted"]
        with runtime.db.session(transaction="read") as session:
            assert session.get(Project, project_id) is None
            assert session.get(Asset, asset_id) is not None
            assert not session.scalars(select(ProjectNode).where(ProjectNode.project_id == project_id)).all()
    finally:
        runtime.operations.pool.shutdown(wait=True)


def test_project_batch_reference_domain_operation_rolls_back_on_missing_resource(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    project_id, group_id = str(uuid4()), str(uuid4())
    try:
        with runtime.db.session(transaction="write") as session:
            session.add(Project(id=project_id, name="Project", name_key="project", created_at_utc="now", updated_at_utc="now"))
            session.add(SubframeCollection(id=group_id, name="Lights", frame_type="light", calibration_state="unknown",
                                           created_at_utc="now", updated_at_utc="now"))
        with pytest.raises(StorageError) as error:
            with runtime.db.session(transaction="write") as session:
                projects.add_references(session, project_id, "/", [
                    {"kind": "subframe_collection", "resource_id": group_id},
                    {"kind": "subframe_collection", "resource_id": str(uuid4())},
                ])
        assert error.value.code == "LIBRARY_RECORD_NOT_FOUND"
        with runtime.db.session(transaction="read") as session:
            assert not session.scalars(select(ProjectNode).where(ProjectNode.project_id == project_id)).all()
    finally:
        runtime.close()


def test_project_domain_checks_node_ownership_before_revision_or_delete(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        with runtime.db.session(transaction="write") as session:
            first = projects.save_project(session, {"name": "First"})
            second = projects.save_project(session, {"name": "Second"})
            node = projects.save_node(session, session.get(Project, first["id"]), {"kind": "folder", "name": "Owned"})
        with runtime.db.session(transaction="write") as session:
            other = session.get(Project, second["id"])
            with pytest.raises(StorageError) as error:
                projects.save_node(session, other, {"name": "Wrong", "revision": 999}, node["id"])
            assert error.value.code == "LIBRARY_RECORD_NOT_FOUND"
            with pytest.raises(StorageError) as error:
                projects.remove(session, other, session.get(ProjectNode, node["id"]))
            assert error.value.code == "INVALID_LIBRARY_REFERENCE"
        with runtime.db.session(transaction="read") as session:
            assert session.get(ProjectNode, node["id"]).name == "Owned"
    finally:
        runtime.close()


def test_project_domain_enforces_revision_for_direct_updates(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        with runtime.db.session(transaction="write") as session:
            created = projects.save_project(session, {"name": "Project"})
        with runtime.db.session(transaction="write") as session:
            updated = projects.save_project(session, {"revision": created["revision"], "name": "Updated"}, created["id"])
        for invalid in (created["revision"], True, None):
            with pytest.raises(StorageError) as error:
                with runtime.db.session(transaction="write") as session:
                    projects.save_project(session, {"revision": invalid, "name": "Wrong"}, created["id"])
            assert error.value.code == "REVISION_CONFLICT"
        with runtime.db.session(transaction="read") as session:
            row = session.get(Project, created["id"])
            assert row.name == "Updated" and row.revision == updated["revision"]
    finally:
        runtime.close()


def test_corrupt_project_parent_cycle_is_reported_without_mutating_tree(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        group_id = str(uuid4())
        with runtime.db.session(transaction="write") as session:
            project = projects.save_project(session, {"name": "Project"})
            owner = session.get(Project, project["id"])
            first = projects.save_node(session, owner, {"kind": "folder", "name": "First"})
            second = projects.save_node(session, owner, {"kind": "folder", "name": "Second", "parent_id": first["id"]})
            session.add(SubframeCollection(id=group_id, name="Lights", frame_type="light", calibration_state="unknown",
                                           created_at_utc="now", updated_at_utc="now"))
            session.flush()
            reference = projects.save_node(session, owner, {"kind": "subframe_collection", "resource_id": group_id,
                                                            "parent_id": second["id"]})
            session.get(ProjectNode, first["id"]).parent_id = second["id"]

        def create_under_cycle(session, owner):
            projects.save_node(session, owner, {"kind": "folder", "name": "New", "parent_id": first["id"]})

        def duplicate_under_cycle(session, owner):
            projects.save_node(session, owner, {"kind": "subframe_collection", "resource_id": group_id})

        def remove_cycle(session, owner):
            projects.remove(session, owner, session.get(ProjectNode, first["id"]))

        def remove_project(session, owner):
            projects.remove(session, owner)

        for operation in (create_under_cycle, duplicate_under_cycle, remove_cycle, remove_project):
            with pytest.raises(StorageError) as error:
                with runtime.db.session(transaction="write") as session:
                    operation(session, session.get(Project, project["id"]))
            assert error.value.code == "RECOVERY_REQUIRED"
        with runtime.db.session(transaction="read") as session:
            assert session.get(ProjectNode, first["id"]).parent_id == second["id"]
            assert session.get(ProjectNode, second["id"]).parent_id == first["id"]
            assert session.get(ProjectNode, reference["id"]) is not None
    finally:
        runtime.close()


def test_project_tree_rejects_children_of_non_folder(tmp_path):
    runtime = StorageRuntime.initialize(tmp_path / "data", {})
    try:
        group_id = str(uuid4())
        with runtime.db.session(transaction="write") as session:
            project = projects.save_project(session, {"name": "Project"})
            owner = session.get(Project, project["id"])
            session.add(SubframeCollection(id=group_id, name="Lights", frame_type="light", calibration_state="unknown",
                                           created_at_utc="now", updated_at_utc="now"))
            session.flush()
            reference = projects.save_node(session, owner, {"kind": "subframe_collection", "resource_id": group_id})
            folder = projects.save_node(session, owner, {"kind": "folder", "name": "Child"})
            session.get(ProjectNode, folder["id"]).parent_id = reference["id"]
        with runtime.db.session(transaction="read") as session:
            with pytest.raises(StorageError) as error:
                projects.subtree(projects.nodes(session, project["id"]), None)
            assert error.value.code == "RECOVERY_REQUIRED"
        with pytest.raises(StorageError) as error:
            with runtime.db.session(transaction="write") as session:
                projects.remove(session, session.get(Project, project["id"]), session.get(ProjectNode, reference["id"]))
        assert error.value.code == "RECOVERY_REQUIRED"
        with runtime.db.session(transaction="read") as session:
            assert session.get(ProjectNode, folder["id"]) is not None
    finally:
        runtime.close()


def test_image_result_role_must_be_explicit():
    from astrophoto.assets.catalog import result_type_from_attributes

    assert result_type_from_attributes({"role": "processed"}) == "image_result"
    assert result_type_from_attributes({"role": "master_frame", "master_type": "unknown"}) == "master_frame"
    for value in (None, {}, {"role": "unknown"}, {"role": []}, {"role": {}}, {"role": None},
                  {"role": "master_frame"}, {"role": "master_frame", "master_type": None}):
        with pytest.raises(StorageError) as error:
            result_type_from_attributes(value)
        assert error.value.code == "RECOVERY_REQUIRED"
