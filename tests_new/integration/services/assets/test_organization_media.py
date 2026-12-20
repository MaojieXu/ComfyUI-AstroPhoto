"""Exercise organization changes through managed file publication and removal."""

from threading import Event

import pytest
from pydantic import ValidationError
from tests_new.integration.services.media.helpers import create_asset_file

from astrophoto_new.core.config.media import MediaSettings
from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError
from astrophoto_new.schemas.assets import AssetQuery, DeleteInput, FileQuery, RelationQuery
from astrophoto_new.schemas.media import (
    AppendTarget,
    HostPathsSource,
    MediaImportInput,
    PlanSelectionSource,
    ProjectTarget,
    RetryImportInput,
)
from astrophoto_new.schemas.organization import ConfirmDelete
from astrophoto_new.schemas.projects import AddAssets, FolderUpdate, ProjectCreate, Version
from astrophoto_new.services.media.deletion import delete, deletion_impact
from astrophoto_new.services.media.frame_deletion import delete_frame, frame_deletion_impact
from astrophoto_new.services.media.imports.commit import commit
from astrophoto_new.services.media.imports.preview import preview
from astrophoto_new.services.media.imports.retry import retry_import
from astrophoto_new.services.media.receipts import import_receipt, operation_detail
from astrophoto_new.services.media.runner import OperationControl
from astrophoto_new.services.projects import ProjectService
from astrophoto_new.storage.media import deletions, publication


@pytest.fixture
def projects(database, asset_service):
    return ProjectService(database, asset_service.tokens)


def _source(tmp_path, *names):
    paths = [tmp_path / name for name in names]
    for path in paths:
        path.write_bytes(b"FITS-CONTENT")
    return HostPathsSource(kind="host_paths", paths=[str(path) for path in paths])


def _run(runner, accepted):
    runner.jobs.pop(accepted.operation_id)(OperationControl(Event(), Event()))


def _link(projects, project, asset_id, folder_id=None):
    request = AddAssets(expected_version=project.row_version, asset_ids=[asset_id])
    projects.add_assets(project.id, folder_id or project.root_folder_id, request)
    return projects.get(project.id)


def _confirmation(impact, key):
    assert impact.allowed
    return DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation, idempotency_key=key)


def test_partial_retry_restores_project_even_when_reselecting_sources(make_media, projects, tmp_path, fits_probe, monkeypatch):
    media, runner = make_media()
    source = _source(tmp_path, "A.fit", "B.fit")
    project = projects.create(ProjectCreate(name="Retry")).result
    destination = ProjectTarget(project_id=project.id, folder_id=project.root_folder_id)
    plan = preview(media, MediaImportInput(media_type="image", source=source, project_target=destination))
    accepted = commit(media, plan.preview_id, "partial")
    publish = publication.publish_asset_stage
    calls = 0

    def fail_second(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("temporary publication failure")
        return publish(*args, **kwargs)

    monkeypatch.setattr(publication, "publish_asset_stage", fail_second)
    _run(runner, accepted)
    partial = import_receipt(media, accepted.operation_id)
    assert partial.status == "partial" and partial.failed[0].unit_index == 1
    replacement = HostPathsSource(kind="host_paths", paths=[source.paths[1]])
    target = {"operation_id": accepted.operation_id, "unit_index": 1}
    revised = preview(media, MediaImportInput(media_type="image", source=replacement, retry_for=target))
    assert revised.project_target == destination
    request = RetryImportInput(unit_indices=[1], preview_id=revised.preview_id, idempotency_key="retry-b")
    _run(runner, retry_import(media, accepted.operation_id, request, caller_scope="workbench"))
    done = import_receipt(media, accepted.operation_id)
    assert done.status == "completed" and calls == 3
    assert projects.get(project.id).asset_count == 2
    assert done.created[0].asset_id == partial.created[0].asset_id
    members = media.assets.list(AssetQuery(project_id=project.id))
    assert {a.id for a in members.items} == {a.asset_id for a in done.created}
    assert members.total == 2


def test_confirmation_binds_displayed_names_even_when_asset_version_is_unchanged(make_media, projects, database):
    media, runner = make_media()
    asset_id, _, version = create_asset_file(database, media.files)
    project = projects.create(ProjectCreate(name="Project")).result
    folder = next(f for f in project.folders if f.parent_id is not None)
    project = _link(projects, project, asset_id, folder.id)
    impact = deletion_impact(media, asset_id)
    assert impact.references[0].folder_path == [folder.name]
    projects.folder_update(project.id, folder.id, FolderUpdate(expected_version=project.row_version, name="New folder"))
    assert media.assets.get(asset_id).row_version == impact.row_version
    with pytest.raises(AstroPhotoError) as stale:
        delete(media, asset_id, _confirmation(impact, "stale"))
    assert stale.value.code == ErrorCode.REVISION_CONFLICT
    assert not runner.jobs


@pytest.mark.parametrize("after_staging", [False, True])
def test_equal_count_reference_replacement_invalidates_queued_delete(make_media, projects, database, monkeypatch, after_staging):
    media, runner = make_media()
    asset_id, _, _ = create_asset_file(database, media.files)
    project = _link(projects, projects.create(ProjectCreate(name="Project")).result, asset_id)
    impact = deletion_impact(media, asset_id)
    accepted = delete(media, asset_id, _confirmation(impact, "replace-position"))
    path = media.files.asset_directory("image", "Source") / "source.fit"

    def replace_position():
        projects.remove_asset(project.id, project.root_folder_id, asset_id, Version(expected_version=project.row_version))
        _link(projects, projects.get(project.id), asset_id)

    if after_staging:
        stage = deletions.stage_asset_removal

        def stage_then_replace(*args, **kwargs):
            staged = stage(*args, **kwargs)
            assert not path.exists()
            replace_position()
            return staged

        monkeypatch.setattr(deletions, "stage_asset_removal", stage_then_replace)
    else:
        replace_position()
    _run(runner, accepted)
    detail = operation_detail(media, accepted.operation_id)
    assert detail.status == "failed" and not detail.cleanup_pending
    assert detail.error.reason_code == ("asset_references_changed" if after_staging else "delete_plan_changed")
    assert path.read_bytes() == b"FITS-CONTENT"
    current = deletion_impact(media, asset_id)
    assert current.allowed and current.row_version == impact.row_version
    assert len(current.references) == 1 and current.references[0].reference_id != impact.references[0].reference_id
    assert projects.get(project.id).row_version == project.row_version + 2


def test_permanent_delete_releases_every_position_and_advances_each_owner_once(make_media, projects, database):
    media, runner = make_media()
    asset_id, _, version = create_asset_file(database, media.files)
    first = _link(projects, projects.create(ProjectCreate(name="First")).result, asset_id)
    child = next(f for f in first.folders if f.parent_id is not None)
    first = _link(projects, first, asset_id, child.id)
    second = _link(projects, projects.create(ProjectCreate(name="Second")).result, asset_id)
    limited, _ = make_media(MediaSettings(max_plan_items=2))
    blocked = deletion_impact(limited, asset_id)
    assert not blocked.allowed and "reference_limit_exceeded" in blocked.blockers
    impact = deletion_impact(media, asset_id)
    assert impact.affected_results == []
    assert {(ref.project_id, ref.folder_id) for ref in impact.references} == {
        (first.id, first.root_folder_id),
        (first.id, child.id),
        (second.id, second.root_folder_id),
    }
    request = _confirmation(impact, "delete-everywhere")
    _run(runner, delete(media, asset_id, request))
    receipt = delete(media, asset_id, request)
    assert receipt.deleted and not receipt.cleanup_pending and not runner.jobs
    assert not media.files.asset_directory("image", "Source").exists()
    assert media.assets.list(AssetQuery()).total == 0
    for project in (first, second):
        current = projects.get(project.id)
        assert current.row_version == project.row_version + 1 and current.asset_count == 0
        assert all(folder.asset_count == 0 for folder in current.folders)


def test_append_and_frame_delete_preserve_sequence_membership(make_media, projects, database, tmp_path, fits_probe):
    media, runner = make_media()
    asset_id, file_id, version = create_asset_file(database, media.files, media_type="sequence")
    project = _link(projects, projects.create(ProjectCreate(name="Project")).result, asset_id)
    refs = media.assets.references(asset_id, RelationQuery(relation="project"))
    source = _source(tmp_path, "Next.fit")
    target = AppendTarget(asset_id=asset_id, expected_version=media.assets.get(asset_id).row_version)
    with pytest.raises(ValidationError):
        MediaImportInput(media_type="sequence", source=source, append_to=target, capture_session_id=1)
    plan = preview(media, MediaImportInput(media_type="sequence", source=source, append_to=target))
    _run(runner, commit(media, plan.preview_id, "append"))
    impact = frame_deletion_impact(media, asset_id, file_id)
    _run(runner, delete_frame(media, asset_id, file_id, _confirmation(impact, "remove-frame")))
    detail = media.assets.get(asset_id)
    assert detail.file_count == 1
    assert projects.get(project.id) == project
    current = media.assets.references(asset_id, RelationQuery(relation="project"))
    assert current.items == refs.items and current.total == 1
    assert current.row_version == refs.row_version + 2
    survivor = media.assets.files(asset_id, FileQuery(expected_version=detail.row_version)).items[0]
    last = frame_deletion_impact(media, asset_id, survivor.file_id)
    assert not last.allowed and last.requires_asset_delete


@pytest.mark.parametrize("deleted", [False, True])
def test_project_destination_survives_plan_and_missing_target_keeps_assets(make_media, projects, tmp_path, fits_probe, deleted):
    media, runner = make_media()
    project = projects.create(ProjectCreate(name="M45")).result
    target = ProjectTarget(project_id=project.id, folder_id=project.root_folder_id)
    plan = preview(media, MediaImportInput(media_type="image", source=_source(tmp_path, "A.fit", "B.fit"), project_target=target))
    final = preview(
        media,
        MediaImportInput(
            media_type="image",
            source=PlanSelectionSource(kind="plan", preview_id=plan.preview_id, indices=[0, 1]),
        ),
    )
    assert final.project_target == target
    accepted = commit(media, final.preview_id, "project-import")
    if deleted:
        projects.delete(project.id, ConfirmDelete(expected_version=project.row_version, confirmed=True))
    _run(runner, accepted)
    receipt = import_receipt(media, accepted.operation_id)
    assert receipt.created_count == 2 and receipt.project_skipped_count == (2 if deleted else 0)
    if not deleted:
        updated = projects.get(project.id)
        assert updated.asset_count == 2 and updated.row_version == project.row_version + 2
