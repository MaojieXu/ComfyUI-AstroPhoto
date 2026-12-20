import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from tests_new.integration.services.media.helpers import create_asset_file

from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.database.engine import create_database_engine
from astrophoto_new.database.models import Project, ProjectFolder
from astrophoto_new.schemas.assets import AssetPatch, AssetQuery, AssetStatisticsQuery, FileQuery, RelationQuery
from astrophoto_new.schemas.organization import ConfirmDelete
from astrophoto_new.schemas.projects import AddAssets, FolderCreate, FolderUpdate, ProjectCreate, ProjectQuery, ProjectUpdate
from astrophoto_new.services.projects import ProjectService


@pytest.fixture
def projects(database, asset_service):
    return ProjectService(database, asset_service.tokens)


def test_calibration_changes_keep_file_and_organization(database, make_media, asset_service, projects):
    media, _ = make_media()
    image, file_id, version = create_asset_file(database, media.files, name="Dark")
    project = projects.create(ProjectCreate(name="M31")).result
    projects.add_assets(project.id, project.root_folder_id, AddAssets(expected_version=1, asset_ids=[image]))
    original = asset_service.get(image)
    patch = AssetPatch(expected_version=original.row_version, frame_type="dark", role="master")
    asset_service.update(image, patch)
    with pytest.raises(AstroPhotoError, match="REVISION_CONFLICT"):
        asset_service.update(image, patch)
    query = AssetQuery(project_id=project.id, frame_type=["dark"], role=["master"])
    assert [row.id for row in asset_service.list(query).items] == [image]
    updated = asset_service.get(image)
    assert updated.is_calibrated == original.is_calibrated
    assert updated.row_version == original.row_version + 1
    assert asset_service.files(image, FileQuery(expected_version=updated.row_version)).items[0].file_id == file_id


def test_project_locations_are_live_and_only_removed_with_their_own_subtree(database, asset_files, asset_service, projects):
    key, _, _ = create_asset_file(database, asset_files)
    first, other = [projects.create(ProjectCreate(name=n)).result for n in ("North", "South")]
    parent = next(f.id for f in first.folders if f.name == "原始素材")
    child = projects.folder_create(first.id, FolderCreate(expected_version=1, parent_id=parent, name="Ha")).result.folder_id
    for version, folder in enumerate((first.root_folder_id, parent, child), start=2):
        projects.add_assets(first.id, folder, AddAssets(expected_version=version, asset_ids=[key]))
    projects.add_assets(other.id, other.root_folder_id, AddAssets(expected_version=1, asset_ids=[key]))
    assert projects.get(first.id).asset_count == 1
    assert {p.id: p.asset_count for p in projects.list(ProjectQuery()).items} == {first.id: 1, other.id: 1}
    populated = projects.list(ProjectQuery(has_assets=True, sort="asset_count"))
    assert [(p.id, p.asset_count) for p in populated.items] == [(other.id, 1), (first.id, 1)]
    assert projects.list(ProjectQuery(has_assets=False)).total == 0
    assert projects.get(first.id).updated_at_utc > first.updated_at_utc
    stats = asset_service.statistics(AssetStatisticsQuery(project_id=first.id)).totals
    assert (stats.asset_count, stats.file_count, stats.total_exposure_s) == (1, 1, 300.0)
    asset_service.update(key, AssetPatch(expected_version=1, name="Renamed"))
    for folder in (first.root_folder_id, parent, child, other.root_folder_id):
        page = asset_service.list(AssetQuery(project_folder_id=folder))
        assert [(row.id, row.name) for row in page.items] == [(key, "Renamed")]
    projects.folder_update(first.id, parent, FolderUpdate(expected_version=5, name="Raw"))
    assert projects.list(ProjectQuery()).items[0].id == first.id
    refs = asset_service.references(key, RelationQuery(relation="project", limit=2))
    assert refs.counts == {"project": 4} and refs.next_cursor
    with pytest.raises(AstroPhotoError, match="INVALID_REQUEST"):
        asset_service.references(key, RelationQuery(after=refs.next_cursor))
    tail = asset_service.references(key, RelationQuery(relation="project", limit=2, after=refs.next_cursor))
    assert tail.next_cursor is None
    locations = refs.items + tail.items
    assert len({r.reference_id for r in locations}) == 4
    assert {r.folder_id: r.folder_path for r in locations} == {
        first.root_folder_id: [],
        parent: ["Raw"],
        child: ["Raw", "Ha"],
        other.root_folder_id: [],
    }
    removed = projects.folder_delete(first.id, parent, ConfirmDelete(expected_version=6, confirmed=True)).result
    assert (removed.removed_folder_count, removed.removed_count, removed.row_version) == (2, 2, 7)
    assert {f.id for f in projects.get(first.id).folders} == {f.id for f in first.folders} - {parent}
    assert projects.delete(first.id, ConfirmDelete(expected_version=7, confirmed=True)).result.removed_count == 1
    assert [r.project_id for r in asset_service.references(key, RelationQuery(relation="project")).items] == [other.id]
    assert asset_service.get(key).row_version == 2
    assert (asset_files.asset_directory("image", "Renamed") / "source.fit").read_bytes() == b"FITS-CONTENT"


def test_project_defaults_rollback_and_reopen(projects, database_path, notifications):
    def interrupt(_mapper, _connection, row):
        if row.parent_id is not None:
            raise RuntimeError("default folder interrupted")

    event.listen(ProjectFolder, "before_insert", interrupt)
    try:
        with pytest.raises(RuntimeError, match="default folder interrupted"):
            projects.create(ProjectCreate(name="Orion"))
    finally:
        event.remove(ProjectFolder, "before_insert", interrupt)
    assert notifications == []
    for committed in (False, True):
        if committed:
            created = projects.create(ProjectCreate(name="Orion")).result
        engine = create_database_engine(database_path, read_only=True)
        try:
            with Session(engine) as db:
                assert list(db.scalars(select(Project.name))) == (["Orion"] if committed else [])
                folders = list(db.scalars(select(ProjectFolder)))
                assert len(folders) == (4 if committed else 0)
                if committed:
                    assert {f.project_id for f in folders} == {created.id}
                    assert {f.parent_id for f in folders} == {None, created.root_folder_id}
        finally:
            engine.dispose()


def test_project_name_and_folder_guards_leave_versions_and_tree_unchanged(projects, asset_service):
    project = projects.create(ProjectCreate(name="Sky")).result
    other = projects.create(ProjectCreate(name="Other")).result
    root = project.root_folder_id
    assert {f.name for f in project.folders if f.parent_id == root} == {"原始素材", "校准素材", "处理结果"}
    with pytest.raises(AstroPhotoError, match="INVALID_REQUEST"):
        projects.create(ProjectCreate(name=" SKY "))
    with pytest.raises(AstroPhotoError, match="INVALID_REQUEST"):
        projects.update(project.id, ProjectUpdate(expected_version=1, name="other"))
    with pytest.raises(AstroPhotoError, match="RESOURCE_NOT_FOUND"):
        projects.folder_create(project.id, FolderCreate(expected_version=1, parent_id=other.root_folder_id, name="Child"))
    with pytest.raises(AstroPhotoError, match="INVALID_REQUEST"):
        projects.folder_create(project.id, FolderCreate(expected_version=1, parent_id=root, name=" 原始素材 "))
    with pytest.raises(AstroPhotoError, match="INVALID_REQUEST"):
        projects.folder_update(project.id, root, FolderUpdate(expected_version=1, name="New"))
    with pytest.raises(AstroPhotoError, match="INVALID_REQUEST"):
        projects.folder_delete(project.id, root, ConfirmDelete(expected_version=1, confirmed=True))
    filters = {"project_id": project.id, "project_folder_id": other.root_folder_id}
    with pytest.raises(AstroPhotoError, match="RESOURCE_NOT_FOUND"):
        asset_service.list(AssetQuery(**filters))
    with pytest.raises(AstroPhotoError, match="RESOURCE_NOT_FOUND"):
        asset_service.statistics(AssetStatisticsQuery(**filters))
    assert projects.get(project.id) == project


def test_project_keyset_across_equal_counts_and_dates(projects):
    for i in range(100):
        projects.create(ProjectCreate(name=f"Target {99 - i:02}"))
    for sort in ("name", "updated", "created", "asset_count"):
        for direction in ("asc", "desc"):
            query = ProjectQuery(limit=17, sort=sort, direction=direction, has_assets=False)
            page = projects.list(query)
            assert page.total == 100
            with pytest.raises(AstroPhotoError):
                projects.list(ProjectQuery(limit=17, after=page.next_cursor, sort=sort, direction=direction, has_assets=True))
            rows = list(page.items)
            while page.next_cursor:
                page = projects.list(query.model_copy(update={"after": page.next_cursor}))
                rows.extend(page.items)
            assert len(rows) == len({r.id for r in rows}) == 100
            values = [
                ((r.name if sort == "name" else r.asset_count if sort == "asset_count" else getattr(r, sort + "_at_utc")), r.id)
                for r in rows
            ]
            assert values == sorted(values, reverse=direction == "desc")
    assert projects.list(ProjectQuery(created_before=rows[-1].created_at_utc)).total == 0
    assert projects.list(ProjectQuery(updated_from=rows[-1].updated_at_utc)).total == 100
