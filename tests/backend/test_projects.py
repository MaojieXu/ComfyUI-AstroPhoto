from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from astrophoto.assets.projects import routes, schemas, service, tree
from astrophoto.core.errors import FailureEvidence, StorageError
from astrophoto.database.catalog_models import AssetName, Project, ProjectNode, SubframeCollection
from astrophoto.database.manager import DatabaseManager
from astrophoto.database.models import Asset


@pytest.fixture
def runtime(tmp_path):
    db = DatabaseManager(tmp_path / "assets.db")
    db.initialize(str(uuid4()), creating=True)
    try:
        yield SimpleNamespace(db=db)
    finally:
        db.engine.dispose()


def create_project(runtime, name="Project"):
    return service.save_project(runtime, schemas.CreateProject(name=name))


def folder(runtime, project_id, name, **fields):
    return service.save_node(runtime, project_id, schemas.CreateFolder(kind="folder", name=name, **fields))


def create_collection(runtime):
    identifier = str(uuid4())
    with runtime.db.session(transaction="write") as session:
        session.add(SubframeCollection(id=identifier, name="Lights", frame_type="light", calibration_state="unknown",
                                       created_at_utc="now", updated_at_utc="now"))
    return identifier


def test_project_delete_removes_tree_without_deleting_asset(runtime):
    asset_id = str(uuid4())
    project_id = create_project(runtime)["id"]
    with runtime.db.session(transaction="write") as session:
        session.add(Asset(id=asset_id, name="original.fit", size_bytes=8, mtime_ns=0))
        session.add(ProjectNode(id=str(uuid4()), project_id=project_id, name="original", name_key="original",
                                kind="image_result", resource_id=asset_id))
    impact = service.read_project(runtime, project_id, schemas.ProjectViewQuery(path="/", view="impact"))
    result = service.remove(runtime, project_id, expected_impact=impact["impact_token"])
    assert result["deleted"] and result["affected_references"] == 1
    with runtime.db.session(transaction="read") as session:
        assert session.get(Project, project_id) is None
        assert session.get(Asset, asset_id) is not None
        assert not session.scalars(select(ProjectNode).where(ProjectNode.project_id == project_id)).all()


def test_project_can_delete_tree_deeper_than_sqlite_cascade_limit(runtime):
    project_id = create_project(runtime)["id"]
    with runtime.db.session(transaction="write") as session:
        parent_id = None
        for _ in range(1001):
            node_id = str(uuid4())
            session.add(ProjectNode(id=node_id, parent_id=parent_id, project_id=project_id,
                                    name="x", name_key="x", kind="folder"))
            parent_id = node_id
    impact = service.read_project(runtime, project_id, schemas.ProjectViewQuery(path="/", view="impact"))
    assert service.remove(runtime, project_id, expected_impact=impact["impact_token"])["deleted"]
    with runtime.db.session(transaction="read") as session:
        assert session.get(Project, project_id) is None
        assert session.get(ProjectNode, parent_id) is None


def test_project_batch_reference_domain_operation_rolls_back_on_missing_resource(runtime):
    project_id = create_project(runtime)["id"]
    group_id = create_collection(runtime)
    batch = schemas.AddReferences(parent_path="/", assets=[
        {"kind": "subframe_collection", "resource_id": group_id},
        {"kind": "subframe_collection", "resource_id": str(uuid4())},
    ])
    with pytest.raises(StorageError, match="LIBRARY_RECORD_NOT_FOUND"):
        service.add_references(runtime, project_id, batch)
    with runtime.db.session(transaction="read") as session:
        assert not session.scalars(select(ProjectNode).where(ProjectNode.project_id == project_id)).all()


def test_references_are_unique_per_folder_and_names_resolve_in_transaction(runtime):
    project_id = create_project(runtime)["id"]
    asset_id = create_collection(runtime)
    with runtime.db.session(transaction="write") as session:
        session.add(AssetName(name_key="lights", resource_id=asset_id))
    folder(runtime, project_id, "A")
    folder(runtime, project_id, "B")
    for path in ("/", "/A", "/B"):
        service.add_references(runtime, project_id, schemas.AddReferences(
            parent_path=path, assets=[{"resource_name": "Lights"}]))
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        service.add_references(runtime, project_id, schemas.AddReferences(
            parent_path="/A", assets=[{"resource_name": "Lights", "name": "Other"}]))


def test_impact_and_pagination_bind_target_identity(runtime):
    project = create_project(runtime)
    node = folder(runtime, project["id"], "A")
    query = schemas.ProjectViewQuery(path="/A", view="children", expected_project_id=project["id"])
    assert service.read_project(runtime, project["id"], query)["target"]["id"] == node["id"]
    impact = service.read_project(runtime, project["id"], schemas.ProjectViewQuery(path="/A", view="impact"))
    folder(runtime, project["id"], "B", parent_id=node["id"])
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        service.remove(runtime, project["id"], node["id"], impact["impact_token"])
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        service.read_project(runtime, project["id"], schemas.ProjectViewQuery(
            path="/A", view="children", expected_node_id=str(uuid4())))


def test_project_read_views_serialize_on_public_route(runtime):
    project_id = create_project(runtime)["id"]
    folder(runtime, project_id, "A")
    route = next(item for item in routes.routes() if item.method == "GET" and item.path.endswith("/{id}"))
    for view in ("children", "descendants", "impact"):
        query = schemas.ProjectViewQuery(path="/A", view=view)
        result = route.action(runtime, SimpleNamespace(path=SimpleNamespace(id=project_id), query=query))
        assert "node_id" not in result
        if view == "impact":
            assert set(result) == {"impact_token", "affected_folders", "affected_references"}
        assert route.serialize(result) == result


def test_project_domain_checks_node_ownership_before_revision_or_delete(runtime):
    first = create_project(runtime, "First")
    second = create_project(runtime, "Second")
    node = folder(runtime, first["id"], "Owned")
    with pytest.raises(StorageError, match="LIBRARY_RECORD_NOT_FOUND"):
        service.save_node(runtime, second["id"], schemas.UpdateNode(name="Wrong", revision=999), node["id"])
    with pytest.raises(StorageError, match="INVALID_LIBRARY_REFERENCE"):
        service.remove(runtime, second["id"], node["id"])
    with runtime.db.session(transaction="read") as session:
        assert session.get(ProjectNode, node["id"]).name == "Owned"


def test_project_domain_enforces_revision_for_direct_updates(runtime):
    created = create_project(runtime)
    updated = service.save_project(runtime, schemas.UpdateProject(revision=created["revision"], name="Updated"),
                                   created["id"])
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        service.save_project(runtime, schemas.UpdateProject(revision=created["revision"], name="Wrong"),
                             created["id"])
    for invalid in (True, None):
        with pytest.raises(ValidationError):
            schemas.UpdateProject(revision=invalid, name="Wrong")
    with runtime.db.session(transaction="read") as session:
        row = session.get(Project, created["id"])
        assert row.name == "Updated" and row.revision == updated["revision"]


def test_corrupt_project_parent_cycle_is_reported_without_mutating_tree(runtime):
    project_id = create_project(runtime)["id"]
    group_id = create_collection(runtime)
    first = folder(runtime, project_id, "First")
    second = folder(runtime, project_id, "Second", parent_id=first["id"])
    resource = schemas.CreateReference(kind="subframe_collection", resource_id=group_id)
    reference = service.save_node(runtime, project_id, schemas.CreateReference(
        kind="subframe_collection", resource_id=group_id, parent_id=second["id"],
    ))
    with runtime.db.session(transaction="write") as session:
        session.get(ProjectNode, first["id"]).parent_id = second["id"]

    for operation in (
        lambda: folder(runtime, project_id, "New", parent_id=first["id"]),
        lambda: service.save_node(runtime, project_id, resource),
        lambda: service.remove(runtime, project_id, first["id"]),
        lambda: service.remove(runtime, project_id),
    ):
        with pytest.raises(StorageError) as caught:
            operation()
        assert caught.value.code == "RECOVERY_REQUIRED"
    with runtime.db.session(transaction="read") as session:
        assert session.get(ProjectNode, first["id"]).parent_id == second["id"]
        assert session.get(ProjectNode, second["id"]).parent_id == first["id"]
        assert session.get(ProjectNode, reference["id"]) is not None


def test_project_tree_rejects_children_of_non_folder(runtime):
    project_id = create_project(runtime)["id"]
    resource = schemas.CreateReference(kind="subframe_collection", resource_id=create_collection(runtime))
    reference = service.save_node(runtime, project_id, resource)
    child = folder(runtime, project_id, "Child")
    with runtime.db.session(transaction="write") as session:
        session.get(ProjectNode, child["id"]).parent_id = reference["id"]
    with pytest.raises(StorageError) as caught:
        service.read_project(runtime, project_id, schemas.ProjectViewQuery())
    assert caught.value.code == "RECOVERY_REQUIRED"
    with pytest.raises(StorageError) as caught:
        service.remove(runtime, project_id, reference["id"])
    assert caught.value.code == "RECOVERY_REQUIRED"
    with runtime.db.session(transaction="read") as session:
        assert session.get(ProjectNode, child["id"]) is not None


def test_project_tree_failures_record_the_observed_stage(runtime):
    with pytest.raises(StorageError) as missing:
        service.read_projects(runtime, schemas.NamedProjectQuery(name="Absent"))
    assert missing.value.diagnostic == FailureEvidence("resolve_project", "lookup_missing")
    project_id = create_project(runtime)["id"]
    folder(runtime, project_id, "Folder")
    with pytest.raises(StorageError) as duplicate:
        folder(runtime, project_id, "Folder")
    assert duplicate.value.diagnostic == FailureEvidence("save_node", "duplicate_resource")
    with pytest.raises(StorageError) as unresolved:
        service.add_references(runtime, project_id, schemas.AddReferences(
            parent_path="/", assets=[{"resource_name": "Absent asset"}]))
    assert unresolved.value.diagnostic == FailureEvidence("bind_project_assets", "lookup_missing")
    with pytest.raises(StorageError) as unknown_node:
        service.read_project(runtime, project_id, schemas.ProjectViewQuery(path="/Missing"))
    assert unknown_node.value.diagnostic == FailureEvidence("resolve_tree_node", "lookup_missing")


def test_project_descendants_keep_hierarchical_order_and_parent_paths():
    rows = [SimpleNamespace(id="b", name="Beta", name_key="beta", parent_id=None),
            SimpleNamespace(id="child", name="Child", name_key="child", parent_id="a"),
            SimpleNamespace(id="a", name="Alpha", name_key="alpha", parent_id=None)]
    assert [(row.id, path) for row, path in tree.descendants_with_paths(rows, None, "/")] == [
        ("a", ""), ("child", "/Alpha"), ("b", ""),
    ]
    assert [(row.id, path) for row, path in tree.descendants_with_paths(rows[:2], "a", "/Alpha/")] == [
        ("child", "/Alpha"),
    ]
