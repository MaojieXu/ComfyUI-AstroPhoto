"""Direct browser imports operate on an isolated database and temporary storage volumes."""

import asyncio
from io import BytesIO
from time import monotonic, sleep
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.client import ClientTimeout
from aiohttp.test_utils import TestClient, TestServer
from sqlalchemy import select

from astrophoto.api.routes import BASE, register_routes
from astrophoto.assets.direct_imports.queries import ENTRY, JOB, PREVIEW
from astrophoto.assets.direct_imports.schemas import PreviewRequest, UploadPath, UploadQuery
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.core.config import AppConfig
from astrophoto.core.errors import StorageError
from astrophoto.database.library_models import AssetImportFrame, LibraryRecord
from astrophoto.database.models import Asset, AssetLocation
from astrophoto.storage.manager import resolve_managed
from astrophoto.app import AstroPhotoRuntime

BROWSER = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}
PATH = BASE + "/library/direct-imports"


@pytest.fixture
def host(tmp_path):
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "d"))
    initialize_storage_runtime(runtime)
    assert runtime.storage is not None, runtime.storage_error
    runtime.trusted_local = True
    yield runtime
    runtime.storage.close()


def payload(storage, files, **extra):
    return {"settings_revision": storage.snapshot("test")["settings_revision"],
            "files": files, "attributes": {"role": "raw"}, **extra}


def manifest(storage, files, **extra):
    return PreviewRequest.model_validate(payload(storage, files, **extra))


def test_subframe_direct_import_uses_one_folder(host):
    files = [{"name": "one.fit", "size_bytes": 3}, {"name": "two.fit", "size_bytes": 3}]
    service = host.storage.direct_imports
    preview = service.preview(manifest(host.storage, files))
    assert preview["file_count"] == 2
    job = service.start(preview["preview_id"], str(uuid4()))
    for entry in job["entries"]:
        service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    result = service.status(job["id"])
    assert result["copied"] == 2
    paths = [host.storage.assets.resolve_asset(entry["id"]) for entry in result["entries"]]
    assert len({p.parent for p in paths}) == 1
    assert {p.name for p in paths} == {"one.fit", "two.fit"}
    with pytest.raises(StorageError, match="one workspace"):
        service.preview(manifest(host.storage, files, parallel=True))


@pytest.mark.parametrize("purpose", [{}, {"master_type": None}])
def test_direct_master_import_persists_unknown_purpose(host, purpose):
    from astrophoto.database.library_models import AssetAttributes

    service = host.storage.direct_imports
    body = {"settings_revision": host.storage.snapshot("test")["settings_revision"],
            "files": [{"name": "master.fit", "size_bytes": 3}],
            "catalog": {"kind": "image_result", "asset_type": "master_frame", "name": "Master", **purpose}}
    preview = service.preview(PreviewRequest.model_validate(body))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"
    with host.storage.db.session() as session:
        assert session.get(AssetAttributes, entry["id"]).attributes["master_type"] == "unknown"
        dates = session.get(LibraryRecord, "catalog_dates_" + entry["id"])
        assert dates.kind == "catalog_dates"
        assert set(dates.data) == {"created_at_utc", "updated_at_utc"}


@pytest.mark.parametrize("missing_project", [False, True])
def test_direct_import_reports_project_association_without_losing_files(host, missing_project):
    from astrophoto.assets.library.batch import resolve
    from astrophoto.assets.projects.schemas import CreateProject, ProjectViewQuery
    from astrophoto.assets.projects.service import read_project, save_project

    storage = host.storage
    project = save_project(storage, CreateProject(name="Project"))
    project_id = str(uuid4()) if missing_project else project["id"]
    body = {"settings_revision": storage.snapshot("test")["settings_revision"],
            "files": [{"name": "a.fit", "size_bytes": 3}, {"name": "b.fit", "size_bytes": 3}],
            "catalog": {"kind": "subframe_collection", "name": "Frames"},
            "project": {"project_id": project_id} if missing_project else {"project_name": "Project"}}
    service = storage.direct_imports
    preview = service.preview(PreviewRequest.model_validate(body))
    job = service.start(preview["preview_id"], str(uuid4()))
    for entry in job["entries"]:
        service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    result = service.status(job["id"])
    assert result["copied"] == 2
    assert all(storage.assets.resolve_asset(entry["id"]).read_bytes() == b"fit" for entry in result["entries"])
    resolved = resolve(storage, "Frames", "subframe_collection", file_name="a.fit")
    assert resolved["member"]["id"] == job["entries"][0]["id"]
    assert resolved["calibration_masters"] == {"items": []}
    if missing_project:
        assert result["project_error"]["code"] == "LIBRARY_RECORD_NOT_FOUND"
    else:
        tree = read_project(storage, project_id, ProjectViewQuery())
        assert len(tree["items"]) == 1
        assert tree["items"][0]["id"] == result["project_reference"]
        assert tree["items"][0]["resource_id"] == job["group_id"]


def test_host_path_import_keeps_files_when_project_association_fails(host, tmp_path):
    from astrophoto.assets.imports.schemas import AgentCatalogImport

    sources = [tmp_path / "first.fit", tmp_path / "second.fit"]
    for source in sources:
        source.write_bytes(b"same")
    request = AgentCatalogImport.model_validate({
        "sources": [str(source) for source in sources],
        "catalog": {"kind": "subframe_collection", "name": "Frames"},
        "project": {"project_id": str(uuid4())},
    })
    service = host.storage.imports
    operation = service.import_catalog(request.sources, request.catalog,
                                       project=request.model_dump(exclude_unset=True)["project"])
    deadline = monotonic() + 10
    while monotonic() < deadline:
        result = service.catalog_status(operation["task"])
        if result["phase"] in {"completed", "failed", "cancelled"}:
            break
        sleep(0.01)
    assert result["status"] == "partial", result
    assert result["receipt"]["copied"] == 2
    assert result["receipt"]["project_error"]["code"] == "LIBRARY_RECORD_NOT_FOUND"
    assert all(source.read_bytes() == b"same" for source in sources)
    with host.storage.db.session() as session:
        frames = list(session.scalars(select(AssetImportFrame)))
    assert len(frames) == 2
    assert all(host.storage.assets.resolve_asset(frame.asset_id).read_bytes() == b"same" for frame in frames)


def test_append_folder_reports_existing_target_and_imports_other_files(host, tmp_path):
    from astrophoto.assets.imports.schemas import AgentCatalogImport

    folder = tmp_path / "frames"
    folder.mkdir()
    first = folder / "first.fit"
    first.write_bytes(b"first")
    request = AgentCatalogImport.model_validate({"sources": [str(folder)],
                                                  "catalog": {"kind": "subframe_collection", "name": "Frames"}})
    service = host.storage.imports

    def wait(task):
        deadline = monotonic() + 10
        while monotonic() < deadline:
            status = service.catalog_status(task)
            if status["phase"] in {"completed", "failed", "cancelled"}:
                return status
            sleep(0.01)
        raise AssertionError("Import did not finish")

    original = wait(service.import_catalog(request.sources, request.catalog)["task"])
    collection_id = original["receipt"]["collection_id"]
    second = folder / "second.fit"
    second.write_bytes(b"second")
    appended = wait(service.append_subframes(collection_id, [str(folder)])["task"])
    assert appended["status"] == "partial", appended
    assert appended["receipt"]["copied"] == appended["receipt"]["failed"] == 1
    assert appended["receipt"]["errors"][0]["code"] == "OBJECT_CONFLICT"
    assert first.read_bytes() == b"first" and second.read_bytes() == b"second"
    with host.storage.db.session() as session:
        members = list(session.scalars(select(AssetImportFrame)))
    assert len(members) == 2
    assert {host.storage.assets.resolve_asset(member.asset_id).read_bytes() for member in members} == {b"first", b"second"}


def test_batch_edit_and_delete_preserve_partial_results(host):
    from astrophoto.assets.library import batch

    storage = host.storage
    service = storage.direct_imports
    ids = []
    for name, notes in (("One", "first"), ("Two", "second")):
        body = {"settings_revision": storage.snapshot("test")["settings_revision"],
                "files": [{"name": name + ".fit", "size_bytes": 3}],
                "catalog": {"kind": "image_result", "name": name, "notes": notes}}
        preview = service.preview(PreviewRequest.model_validate(body))
        job = service.start(preview["preview_id"], str(uuid4()))
        entry = job["entries"][0]
        service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
        ids.append(entry["id"])

    items = [{"name": "One"}, {"name": "Missing"}, {"kind": "image_result", "id": ids[1]}]
    response = batch.edit(storage, batch.EditRequest.model_validate({"items": items, "patch": {"gain": 7}}))
    batch.BatchResult.model_validate(response)
    assert [item["status"] for item in response["items"]] == ["succeeded", "failed", "succeeded"]
    assert response["items"][1]["error"]["code"] == "LIBRARY_RECORD_NOT_FOUND"
    assert [batch.resolve(storage, name)["resource"]["notes"] for name in ("One", "Two")] == ["first", "second"]
    assert [batch.resolve(storage, name)["resource"]["gain"] for name in ("One", "Two")] == [7, 7]

    impacts = batch.impacts(storage, batch.ImpactRequest.model_validate({"items": items}))
    batch.BatchResult.model_validate(impacts)
    token1 = impacts["items"][0]["result"]["impact_revision"]
    token2 = impacts["items"][2]["result"]["impact_revision"]
    deletion = batch.delete(storage, batch.DeleteBatch.model_validate({"items": [
        {"name": "One", "impact_revision": token1},
        {"name": "Missing", "impact_revision": token1},
        {"kind": "image_result", "id": ids[1], "impact_revision": "stale"},
    ]}))
    batch.BatchResult.model_validate(deletion)
    assert [item["status"] for item in deletion["items"]] == ["succeeded", "failed", "failed"]
    assert deletion["items"][2]["error"]["code"] == "REVISION_CONFLICT"
    assert storage.assets.resolve_asset(ids[1]).read_bytes() == b"fit"
    assert batch.delete(storage, batch.DeleteBatch.model_validate({"items": [
        {"kind": "image_result", "id": ids[1], "impact_revision": token2},
    ]}))["items"][0]["status"] == "succeeded"


def test_batch_delete_collection_members_uses_independent_confirmations(host):
    from astrophoto.assets.library import batch

    storage = host.storage
    service = storage.direct_imports
    body = {"settings_revision": storage.snapshot("test")["settings_revision"],
            "files": [{"name": "a.fit", "size_bytes": 3}, {"name": "b.fit", "size_bytes": 3},
                      {"name": "c.fit", "size_bytes": 3}],
            "catalog": {"kind": "subframe_collection", "name": "Frames"}}
    preview = service.preview(PreviewRequest.model_validate(body))
    job = service.start(preview["preview_id"], str(uuid4()))
    for entry in job["entries"]:
        service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    paths = [storage.assets.resolve_asset(entry["id"]) for entry in job["entries"]]
    items = [{"kind": "subframe_collection", "id": job["group_id"], "member_id": entry["id"]}
             for entry in job["entries"]]
    resolved = batch.impacts(storage, batch.ImpactRequest.model_validate({"items": [
        {"name": "Frames", "file_name": "a.fit"}, {"name": "Frames", "file_name": "missing.fit"},
    ]}))["items"]
    assert resolved[0]["member_id"] == job["entries"][0]["id"]
    assert resolved[1]["error"]["code"] == "FILE_NOT_FOUND"
    impacts = batch.impacts(storage, batch.ImpactRequest.model_validate({"items": items}))["items"]
    delete_items = [{**item, "impact_revision": impact["result"]["impact_revision"]}
                    for item, impact in zip(items, impacts, strict=True)]
    paths[2].write_bytes(b"changed")
    result = batch.delete(storage, batch.DeleteBatch.model_validate({"items": delete_items}))["items"]
    assert [item["status"] for item in result] == ["succeeded", "succeeded", "failed"]
    assert result[2]["error"]["code"] == "REVISION_CONFLICT"
    assert all(not path.exists() for path in paths[:2])
    assert paths[2].read_bytes() == b"changed"
    assert batch.resolve(storage, "Frames")["resource"]["count"] == 1


def test_batch_apply_preset_updates_only_matching_camera_and_known_fields(host):
    from astrophoto.assets.library import batch
    from astrophoto.equipment.devices.schemas import CaptureFields, CreateDevice
    from astrophoto.equipment.trains.schemas import CreateTrain

    storage = host.storage
    cameras = [storage.equipment.create_equipment(CreateDevice(
        equipment_type="camera", name=name, product_name="Camera")) for name in ("Camera 1", "Camera 2")]
    preset = storage.equipment.create_preset(cameras[0]["id"], CaptureFields(gain=42))["preset"]
    service = storage.direct_imports
    for index, camera in enumerate(cameras):
        body = {"settings_revision": storage.snapshot("test")["settings_revision"],
                "files": [{"name": f"image{index}.fit", "size_bytes": 3}],
                "catalog": {"kind": "image_result", "name": f"Image {index}",
                            "camera_id": camera["id"], "iso": 800, "gain": 2}}
        preview = service.preview(PreviewRequest.model_validate(body))
        job = service.start(preview["preview_id"], str(uuid4()))
        service.put(job["id"], job["entries"][0]["id"], 3, BytesIO(b"fit").read)
    train = storage.optical_trains.create_train(CreateTrain(name="Train", camera_id=cameras[0]["id"]))
    body = {"settings_revision": storage.snapshot("test")["settings_revision"],
            "files": [{"name": "frame.fit", "size_bytes": 3}],
            "catalog": {"kind": "subframe_collection", "name": "Group", "equipment_train_id": train["id"],
                        "iso": 400}}
    preview = service.preview(PreviewRequest.model_validate(body))
    group_job = service.start(preview["preview_id"], str(uuid4()))
    service.put(group_job["id"], group_job["entries"][0]["id"], 3, BytesIO(b"fit").read)
    result = batch.apply_preset(storage, batch.ApplyPreset.model_validate({
        "preset_id": preset["id"], "items": [{"name": "Image 0"}, {"name": "Image 1"},
                                               {"name": "Missing"}, {"name": "Group"}],
    }))
    batch.BatchResult.model_validate(result)
    assert [item["status"] for item in result["items"]] == ["succeeded", "failed", "failed", "succeeded"]
    assert result["items"][1]["error"]["code"] == "CAMERA_MISMATCH"
    first, second = (batch.resolve(storage, name)["resource"] for name in ("Image 0", "Image 1"))
    assert (first["gain"], first["iso"]) == (42, 800)
    assert (second["gain"], second["iso"]) == (2, 800)
    group = batch.resolve(storage, "Group")["resource"]
    assert (group["gain"], group["iso"]) == (42, 400)


def test_catalog_filters_combine_project_type_camera_and_unknown(host):
    from astrophoto.assets.catalog import service as catalog_service
    from astrophoto.assets.catalog.schemas import CatalogQuery
    from astrophoto.assets.projects.schemas import CreateProject
    from astrophoto.assets.projects.service import save_project
    from pydantic import ValidationError
    from astrophoto.equipment.devices.schemas import CreateDevice, PatchDevice
    from astrophoto.equipment.trains.schemas import CreateTrain

    storage = host.storage
    camera = storage.equipment.create_equipment(CreateDevice(
        equipment_type="camera", name="Camera", product_name="Camera"))
    project = save_project(storage, CreateProject(name="Project"))
    for name, gain, link in (("Known", 5, True), ("Unknown", None, True), ("Outside", None, False)):
        catalog = {"kind": "image_result", "name": name, "camera_id": camera["id"]}
        if gain is not None:
            catalog["gain"] = gain
        body = {"settings_revision": storage.snapshot("test")["settings_revision"],
                "files": [{"name": name + ".fit", "size_bytes": 3}], "catalog": catalog}
        if link:
            body["project"] = {"project_id": project["id"]}
        preview = storage.direct_imports.preview(PreviewRequest.model_validate(body))
        job = storage.direct_imports.start(preview["preview_id"], str(uuid4()))
        storage.direct_imports.put(job["id"], job["entries"][0]["id"], 3, BytesIO(b"fit").read)
    query = CatalogQuery.model_validate({"project_name": "project", "asset_type": "image_result",
                                         "camera": "camera", "unknown": "gain"})
    result = catalog_service.list_resources(storage, "assets", query.model_dump(exclude_unset=True))
    assert [item["name"] for item in result["items"]] == ["Unknown"]
    query = CatalogQuery.model_validate({"project_id": project["id"], "gain": "5"})
    result = catalog_service.list_resources(storage, "assets", query.model_dump(exclude_unset=True))
    assert [item["name"] for item in result["items"]] == ["Known"]
    train = storage.optical_trains.create_train(CreateTrain(name="Group", camera_id=camera["id"]))
    body = {"settings_revision": storage.snapshot("test")["settings_revision"],
            "files": [{"name": "group.fit", "size_bytes": 3}],
            "catalog": {"kind": "subframe_collection", "name": "Collection", "equipment_train_id": train["id"]}}
    preview = storage.direct_imports.preview(PreviewRequest.model_validate(body))
    job = storage.direct_imports.start(preview["preview_id"], str(uuid4()))
    storage.direct_imports.put(job["id"], job["entries"][0]["id"], 3, BytesIO(b"fit").read)
    storage.equipment.update_equipment(camera["id"], PatchDevice(name="Renamed"))
    query = CatalogQuery.model_validate({"camera_id": camera["id"]})
    result = catalog_service.list_resources(storage, "assets", query.model_dump(exclude_unset=True))
    assert {item["name"] for item in result["items"]} == {"Known", "Unknown", "Outside", "Collection"}
    query = CatalogQuery.model_validate({"camera": "renamed"})
    result = catalog_service.list_resources(storage, "assets", query.model_dump(exclude_unset=True))
    assert {item["name"] for item in result["items"]} == {"Known", "Unknown", "Outside", "Collection"}
    query = CatalogQuery.model_validate({"camera": "Camera"})
    assert catalog_service.list_resources(storage, "assets", query.model_dump(exclude_unset=True))["items"] == []
    query = CatalogQuery.model_validate({"camera_id": camera["id"], "unknown": "camera"})
    assert catalog_service.list_resources(storage, "assets", query.model_dump(exclude_unset=True))["items"] == []
    query = CatalogQuery.model_validate({"camera_id": str(uuid4())})
    assert catalog_service.list_resources(storage, "assets", query.model_dump(exclude_unset=True))["items"] == []
    with pytest.raises(ValidationError):
        CatalogQuery.model_validate({"camera_id": "not-a-uuid"})


def test_named_use_cases_preserve_identity_and_delete_confirmation(host, tmp_path):
    from astrophoto.assets.library import named

    storage = host.storage
    service = storage.direct_imports
    body = {"settings_revision": storage.snapshot("test")["settings_revision"],
            "files": [{"name": "first.fit", "size_bytes": 3}],
            "catalog": {"kind": "subframe_collection", "name": "Frames", "notes": "original"}}
    preview = service.preview(PreviewRequest.model_validate(body))
    job = service.start(preview["preview_id"], str(uuid4()))
    service.put(job["id"], job["entries"][0]["id"], 3, BytesIO(b"fit").read)
    first = named.subframes(storage, named.SubframesInput(name="Frames", limit=1))
    assert first["collection_id"] == job["group_id"]
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        named.subframes(storage, named.SubframesInput(name="Frames", expected_collection_id=str(uuid4())))
    updated = named.update(storage, named.UpdateInput(name="Frames", patch={"gain": 10}, expected_id=job["group_id"]))
    assert updated["resource"]["notes"] == "original" and updated["resource"]["gain"] == 10

    source = tmp_path / "second.fit"
    source.write_bytes(b"second")
    task = named.append(storage, named.AppendInput(name="Frames", sources=[str(source)]))
    deadline = monotonic() + 10
    while monotonic() < deadline:
        status = storage.imports.catalog_status(task["task"])
        if status["phase"] in {"completed", "failed", "cancelled"}:
            break
        sleep(0.01)
    assert status["receipt"]["copied"] == 1, status
    page = named.subframes(storage, named.SubframesInput(name="Frames", limit=1,
                            after=first["items"][0]["id"], expected_collection_id=job["group_id"]))
    assert page["items"][0]["file_name"] == "second.fit"
    selection = named.Selection(name="Frames", file_name="second.fit")
    impact = named.impact(storage, selection)
    with pytest.raises(StorageError, match="REVISION_CONFLICT"):
        named.delete(storage, named.DeleteInput(name="Frames", file_name="second.fit",
                     expected_id=str(uuid4()), impact_revision=impact["impact_revision"]))
    deleted = named.delete(storage, named.DeleteInput(name="Frames", file_name="second.fit",
                           expected_id=job["group_id"], expected_member_id=impact["member_id"],
                           impact_revision=impact["impact_revision"]))
    assert deleted["id"] == impact["member_id"] and source.read_bytes() == b"second"


def test_stage_cleanup_failure_preserves_original_error_and_recoverable_marker(host, monkeypatch, caplog):
    from astrophoto.assets.direct_imports import service as direct_import

    service = host.storage.direct_imports
    preview = service.preview(manifest(host.storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]

    def fail_cleanup(_stage):
        raise OSError("injected cleanup failure")

    with monkeypatch.context() as patch:
        patch.setattr(direct_import, "remove_stage", fail_cleanup)
        with pytest.raises(StorageError, match="SOURCE_CHANGED"):
            service.put(job["id"], entry["id"], 3, BytesIO(b"").read)
    with host.storage.db.session(transaction="read") as session:
        data = session.get(LibraryRecord, entry["id"]).data
        assert data["writing"] is True and data["error"] == "SOURCE_CHANGED"
    root = host.storage.workspaces.require(data["workspace_id"])
    assert (root / ".staging" / f"direct-{entry['id']}.part").exists()
    assert "injected cleanup failure" in caplog.text
    result = service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    assert result["status"] == "copied"
    assert host.storage.assets.resolve_asset(entry["id"]).read_bytes() == b"fit"


def test_stage_state_cleanup_failure_preserves_original_error_and_retries(host, monkeypatch, caplog):
    from astrophoto.assets.direct_imports import queries

    service = host.storage.direct_imports
    preview = service.preview(manifest(host.storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    get_entry = queries.entry
    fault = {"armed": False}

    def read_failure(_size):
        fault["armed"] = True
        return b""

    def fail_cleanup_state(*args):
        if fault["armed"]:
            fault["armed"] = False
            raise RuntimeError("injected state cleanup failure")
        return get_entry(*args)

    with monkeypatch.context() as patch:
        patch.setattr(queries, "entry", fail_cleanup_state)
        with pytest.raises(StorageError, match="SOURCE_CHANGED"):
            service.put(job["id"], entry["id"], 3, read_failure)
    with host.storage.db.session(transaction="read") as session:
        data = session.get(LibraryRecord, entry["id"]).data
        assert data["writing"] is True and data["error"] == "SOURCE_CHANGED"
    assert "injected state cleanup failure" in caplog.text
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"


def test_recording_upload_failure_cannot_replace_original_error(host, monkeypatch, caplog):
    service = host.storage.direct_imports
    preview = service.preview(manifest(host.storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]

    def fail_record(*_args):
        raise RuntimeError("injected failure recording")

    with monkeypatch.context() as patch:
        patch.setattr(service, "_failure", fail_record)
        with pytest.raises(StorageError, match="SOURCE_CHANGED"):
            service.put(job["id"], entry["id"], 3, BytesIO(b"").read)
    assert "injected failure recording" in caplog.text
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"


def test_rejected_publication_cleanup_failure_preserves_error_and_retry(host, monkeypatch, caplog):
    from astrophoto.assets.direct_imports import service as direct_import

    service = host.storage.direct_imports
    preview = service.preview(manifest(host.storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]

    def reject_publication(*_args):
        raise FileExistsError("injected publication conflict")

    def fail_cleanup(*_args, **_kwargs):
        raise OSError("injected discard failure")

    with monkeypatch.context() as patch:
        patch.setattr(direct_import, "publish_object", reject_publication)
        patch.setattr(service, "_clear_write", fail_cleanup)
        with pytest.raises(StorageError, match="OBJECT_CONFLICT"):
            service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    with host.storage.db.session(transaction="read") as session:
        data = session.get(LibraryRecord, entry["id"]).data
        assert data["writing"] is True and data["publish_stat"]
    assert "injected discard failure" in caplog.text
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"


def test_staged_directory_cleanup_failure_preserves_original_error(host, monkeypatch, caplog):
    from pathlib import Path

    service = host.storage.direct_imports
    preview = service.preview(manifest(host.storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    remove_directory = Path.rmdir
    directory_identity = service.registry.directory_identity

    def fail_identity(path):
        if path.name.startswith("direct-dir-"):
            raise RuntimeError("injected directory identity failure")
        return directory_identity(path)

    def fail_staged_directory(path):
        if path.name.startswith("direct-dir-"):
            raise OSError("injected staged directory cleanup failure")
        return remove_directory(path)

    with monkeypatch.context() as patch:
        patch.setattr(service.registry, "directory_identity", fail_identity)
        patch.setattr(Path, "rmdir", fail_staged_directory)
        with pytest.raises(RuntimeError, match="injected directory identity failure"):
            service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    assert "injected staged directory cleanup failure" in caplog.text
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"


@pytest.mark.parametrize("verification_fails", [False, True])
@pytest.mark.parametrize("failure_kind", ["runtime", "integrity", "no_space"])
def test_staged_file_identity_commit_receipt_failure_preserves_bytes(host, monkeypatch, caplog, verification_fails, failure_kind):
    from contextlib import contextmanager
    import errno
    from sqlalchemy.exc import IntegrityError

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    original_session = storage.db.session
    original_file = service._file
    injected = False
    verification_injected = False
    failure = {"integrity": lambda: IntegrityError("insert", {}, Exception("injected database failure")),
               "no_space": lambda: OSError(errno.ENOSPC, "injected no space"),
               "runtime": lambda: RuntimeError("injected file identity receipt failure")}[failure_kind]()

    @contextmanager
    def fail_after_commit(*args, **kwargs):
        nonlocal injected
        with original_session(*args, **kwargs) as session:
            yield session
            row = session.get(LibraryRecord, entry["id"]) if kwargs.get("transaction") == "write" else None
            committed_stat = bool(row and row.data.get("publish_stat"))
        if committed_stat and not injected:
            injected = True
            raise failure

    def file_with_failure(*args):
        nonlocal verification_injected
        if injected and verification_fails and not verification_injected:
            verification_injected = True
            raise OSError("injected identity verification failure")
        return original_file(*args)

    with monkeypatch.context() as patch:
        patch.setattr(storage.db, "session", fail_after_commit)
        patch.setattr(service, "_file", file_with_failure)
        with pytest.raises(StorageError if failure_kind == "no_space" else type(failure)) as caught:
            service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
        if failure_kind == "no_space":
            assert caught.value.code == "INSUFFICIENT_DISK_SPACE" and caught.value.__cause__ is failure
        else:
            assert caught.value is failure
    if verification_fails:
        assert "Could not verify direct import staged file identity" in caplog.text
    with original_session(transaction="read") as session:
        data = session.get(LibraryRecord, entry["id"]).data
    root = storage.workspaces.require(data["workspace_id"])
    assert (root / ".staging" / f"direct-{entry['id']}.part").read_bytes() == b"fit"
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"").read)["status"] == "copied"


def test_staged_file_identity_rollback_cleans_unregistered_bytes(host, monkeypatch):
    from contextlib import contextmanager

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    original_session = storage.db.session

    @contextmanager
    def fail_before_commit(*args, **kwargs):
        with original_session(*args, **kwargs) as session:
            yield session
            row = session.get(LibraryRecord, entry["id"]) if kwargs.get("transaction") == "write" else None
            if row and row.data.get("publish_stat"):
                raise RuntimeError("injected pre-commit identity failure")

    with monkeypatch.context() as patch:
        patch.setattr(storage.db, "session", fail_before_commit)
        with pytest.raises(RuntimeError, match="pre-commit identity failure"):
            service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    with original_session(transaction="read") as session:
        data = session.get(LibraryRecord, entry["id"]).data
    root = storage.workspaces.require(data["workspace_id"])
    assert "publish_stat" not in data and not (root / ".staging" / f"direct-{entry['id']}.part").exists()
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"


@pytest.mark.parametrize("integrity_failure", [False, True])
def test_publish_commit_error_does_not_delete_published_file(host, monkeypatch, integrity_failure):
    from contextlib import contextmanager
    from sqlalchemy.exc import IntegrityError

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    original_session = storage.db.session
    injected = False
    failure = (IntegrityError("commit", {}, Exception("injected receipt failure")) if integrity_failure
               else FileExistsError("injected post-commit failure"))

    @contextmanager
    def fail_after_commit(*args, **kwargs):
        nonlocal injected
        with original_session(*args, **kwargs) as session:
            yield session
            row = session.get(LibraryRecord, entry["id"]) if kwargs.get("transaction") == "write" else None
            copied = bool(row and row.data.get("status") == "copied")
        if copied and not injected:
            injected = True
            raise failure

    with monkeypatch.context() as patch:
        patch.setattr(storage.db, "session", fail_after_commit)
        with pytest.raises(IntegrityError if integrity_failure else StorageError) as caught:
            service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
        if integrity_failure:
            assert caught.value is failure
        else:
            assert caught.value.code == "INTERNAL_STORAGE_ERROR" and caught.value.__cause__ is failure
    assert storage.assets.resolve_asset(entry["id"]).read_bytes() == b"fit"
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"").read)["status"] == "copied"


def test_http_publish_commit_error_preserves_queryable_completed_result(host, monkeypatch):
    from contextlib import contextmanager
    from sqlalchemy.exc import IntegrityError

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    original_session = storage.db.session
    injected = False

    @contextmanager
    def fail_after_commit(*args, **kwargs):
        nonlocal injected
        with original_session(*args, **kwargs) as session:
            yield session
            row = session.get(LibraryRecord, entry["id"]) if kwargs.get("transaction") == "write" else None
            copied = bool(row and row.data.get("status") == "copied")
        if copied and not injected:
            injected = True
            raise IntegrityError("commit", {}, Exception("private receipt failure"))

    async def exercise():
        routes = web.RouteTableDef()
        register_routes(routes, host)
        app = web.Application()
        app.add_routes(routes)
        async with TestClient(TestServer(app)) as client:
            with monkeypatch.context() as patch:
                patch.setattr(storage.db, "session", fail_after_commit)
                response = await client.put(PATH + f"/{job['id']}/files/{entry['id']}", data=b"fit", headers=BROWSER)
                result = await response.json()
                assert response.status == 500 and result["error"]["code"] == "INTERNAL_STORAGE_ERROR"
                assert "private receipt failure" not in str(result)
            status = await client.get(PATH + "/" + job["id"], headers=BROWSER)
            result = await status.json()
            assert status.status == 200 and result["phase"] == "completed"
            assert result["entries"][0]["status"] == "copied"
            assert storage.assets.resolve_asset(entry["id"]).read_bytes() == b"fit"
    asyncio.run(exercise())


@pytest.mark.parametrize("verification_fails", [False, True])
@pytest.mark.parametrize("no_space", [False, True])
def test_directory_intent_commit_receipt_failure_preserves_retry(host, monkeypatch, caplog, verification_fails, no_space):
    from contextlib import contextmanager
    import errno
    from astrophoto.database.library_models import LibraryRecord

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    original_session = storage.db.session
    original_file = service._file
    injected = False
    verification_injected = False
    failure = OSError(errno.ENOSPC, "injected no space") if no_space else RuntimeError("injected post-commit receipt failure")

    @contextmanager
    def fail_after_commit(*args, **kwargs):
        nonlocal injected
        with original_session(*args, **kwargs) as session:
            yield session
            row = session.get(LibraryRecord, entry["id"]) if kwargs.get("transaction") == "write" else None
            committed_intent = bool(row and row.data.get("directory_intent"))
        if committed_intent and not injected:
            injected = True
            raise failure

    def file_with_failure(*args):
        nonlocal verification_injected
        if injected and verification_fails and not verification_injected:
            verification_injected = True
            raise OSError("injected intent verification failure")
        return original_file(*args)

    with monkeypatch.context() as patch:
        patch.setattr(storage.db, "session", fail_after_commit)
        patch.setattr(service, "_file", file_with_failure)
        with pytest.raises(StorageError if no_space else RuntimeError) as caught:
            service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
        if no_space:
            assert caught.value.code == "INSUFFICIENT_DISK_SPACE" and caught.value.__cause__ is failure
        else:
            assert caught.value is failure
    if verification_fails:
        assert "Could not verify direct import directory intent" in caplog.text
    with original_session(transaction="read") as session:
        data = session.get(LibraryRecord, entry["id"]).data
    root = storage.workspaces.require(data["workspace_id"])
    assert (root / data["directory_intent"]["stage"]).is_dir()
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"


def test_directory_intent_rollback_cleans_unregistered_staging(host, monkeypatch):
    from contextlib import contextmanager
    from astrophoto.database.library_models import LibraryRecord

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    original_session = storage.db.session
    staged = []

    @contextmanager
    def fail_before_commit(*args, **kwargs):
        with original_session(*args, **kwargs) as session:
            yield session
            row = session.get(LibraryRecord, entry["id"]) if kwargs.get("transaction") == "write" else None
            if row and row.data.get("directory_intent"):
                staged.append(row.data["directory_intent"]["stage"])
                raise RuntimeError("injected pre-commit failure")

    with monkeypatch.context() as patch:
        patch.setattr(storage.db, "session", fail_before_commit)
        with pytest.raises(RuntimeError, match="pre-commit failure"):
            service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    with original_session(transaction="read") as session:
        data = session.get(LibraryRecord, entry["id"]).data
    root = storage.workspaces.require(data["workspace_id"])
    assert staged and "directory_intent" not in data and not (root / staged[0]).exists()
    assert service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)["status"] == "copied"


def test_manifest_and_direct_upload_routes(host):
    async def run():
        routes = web.RouteTableDef()
        register_routes(routes, host)
        app = web.Application()
        app.add_routes(routes)
        async with TestClient(TestServer(app), timeout=ClientTimeout(total=20)) as client:
            manifest = payload(host.storage, [{"name": f"Light_{i:04}.fit", "size_bytes": 4} for i in range(1000)])
            second_name = manifest["files"][1]["name"]
            manifest["files"][1]["name"] = manifest["files"][0]["name"]
            request = await client.post(PATH + "/preview", json=manifest)
            assert request.status == 403
            request = await client.post(PATH + "/preview", json=manifest, headers=BROWSER)
            assert request.status == 409
            assert (await request.json())["error"]["code"] == "OBJECT_CONFLICT"
            manifest["files"][1]["name"] = second_name
            request = await client.post(PATH + "/preview", json=manifest, headers=BROWSER)
            assert request.status == 200, await request.text()
            preview = await request.json()
            assert preview["file_count"] == 1000
            start = {"preview_id": preview["preview_id"], "idempotency_key": str(uuid4())}
            job_req = await client.post(PATH, json=start, headers=BROWSER)
            assert job_req.status == 201, await job_req.text()
            job = await job_req.json()
            entries = job["entries"]
            assert "workspaces" not in job
            assert {entry["workspace_id"] for entry in entries} == {host.storage.initial_workspace_id}
            rejected = await client.put(PATH + f"/{job['id']}/files/{entries[0]['id']}?extra=1",
                                        data=b"fits", headers=BROWSER)
            assert rejected.status == 422
            assert (await rejected.json())["error"]["code"] == "INVALID_REQUEST"
            for frame in (entries[1], entries[0], entries[1]):
                put = await client.put(PATH + f"/{job['id']}/files/{frame['id']}", data=b"fits", headers=BROWSER)
                assert put.status == 200, await put.text()
            assert not (host.storage.root / "runtime/library-uploads").exists()
            with host.storage.db.session() as session:
                locations = list(session.scalars(select(AssetLocation)))
                paths = [resolve_managed(host.storage.workspaces, item) for item in locations]
                assert len(paths) == 2 and paths[0].parent == paths[1].parent
                assert {path.name for path in paths} == {"Light_0000.fit", "Light_0001.fit"}
                assert all(p.read_bytes() == b"fits" for p in paths)
                links = list(session.scalars(select(AssetImportFrame)))
                assert {link.group_id for link in links} == {job["group_id"]}
                assert {link.frame_index for link in links} == {0, 1}
            assert host.storage.library.get_asset(entries[0]["id"])["name"] == manifest["files"][0]["name"]
            groups = await client.get(BASE + "/library/import-groups", headers=BROWSER)
            group, = (await groups.json())["items"]
            assert group["id"] == job["group_id"] and group["count"] == 2
            members = await client.get(BASE + f"/catalog/subframe_collection/{group['id']}/files", headers=BROWSER)
            assert [item["id"] for item in (await members.json())["items"]] == [entry["id"] for entry in entries[:2]]
            progress = next(item for item in host.storage.operations.recent_receipts() if item["operation_id"] == job["id"])
            assert progress["receipt"]["direct_import"] and progress["receipt"]["copied"] == 2
            removed = await client.delete(BASE + f"/library/assets/{entries[0]['id']}",
                                        json={}, headers=BROWSER)
            assert removed.status == 200, await removed.text()
            assert sum(path.is_file() for path in paths) == 1
            cancelled = await client.delete(PATH + "/" + job["id"], headers=BROWSER)
            data = await cancelled.json()
            assert data["phase"] == "cancelled" and data["copied"] == 2 and data["pending"] == 998
            repeat = await client.post(PATH, json=start, headers=BROWSER)
            assert (await repeat.json())["phase"] == "cancelled"

    asyncio.run(run())


def test_upload_contract_validates_manifest_before_creating_a_job(host):
    async def run():
        table = web.RouteTableDef()
        register_routes(table, host)
        app = web.Application()
        app.add_routes(table)
        async with TestClient(TestServer(app)) as client:
            row = {"name": "one.fit", "size_bytes": 3}
            request = payload(host.storage, [row])
            for changes, status, code in (
                ({"files": []}, 422, "INVALID_SOURCES"),
                ({"files": [], "unexpected": True}, 422, "INVALID_REQUEST"),
                ({"files": [{**row, "size_bytes": True}]}, 422, "INVALID_REQUEST"),
                ({"files": [{**row, "last_modified_ms": None}]}, 422, "INVALID_REQUEST"),
                ({"files": [{**row, "extra": 4}]}, 422, "INVALID_REQUEST"),
                ({"settings_revision": "1"}, 409, "REVISION_CONFLICT"),
                ({"workspace_ids": [host.storage.initial_workspace_id]}, 422, "INVALID_REQUEST"),
            ):
                response = await client.post(PATH + "/preview", json={**request, **changes}, headers=BROWSER)
                assert response.status == status
                assert (await response.json())["error"]["code"] == code
            response = await client.post(PATH + "/preview", json={"files": []}, headers=BROWSER)
            assert response.status == 422
            assert (await response.json())["error"]["code"] == "INVALID_REQUEST"
            response = await client.post(PATH + "/preview", json=request, headers={**BROWSER, "Authorization": "test"})
            assert response.status == 403
            assert (await response.json())["error"]["code"] == "UNAUTHORIZED_LIBRARY_OPERATION"
            response = await client.post(PATH + "/preview", json=request, headers=BROWSER)
            assert response.status == 200
            plan = await response.json()
            assert "calibration" not in plan
            response = await client.post(PATH, json={"preview_id": plan["preview_id"], "idempotency_key": ""}, headers=BROWSER)
            assert response.status == 422
            assert (await response.json())["error"]["code"] == "INVALID_IDEMPOTENCY_KEY"
            response = await client.get(PATH + "/" + plan["preview_id"], headers=BROWSER)
            assert response.status == 404
            assert (await response.json())["error"]["code"] == "OPERATION_NOT_FOUND"

    asyncio.run(run())


@pytest.mark.parametrize("replace_directory", [False, True])
def test_restart_after_direct_import_directory_publication(host, monkeypatch, replace_directory):
    from astrophoto.assets.direct_imports import service as direct_import

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    with monkeypatch.context() as patch:
        publish = direct_import.publish_object

        def interrupt(stage, dest):
            if not stage.is_dir():
                raise StorageError("DATABASE_INVALID")
            publish(stage, dest)

        patch.setattr(direct_import, "publish_object", interrupt)
        with pytest.raises(StorageError, match="DATABASE_INVALID"):
            service.put(job["id"], entry["id"], 3, BytesIO(b"fit").read)
    with storage.db.session() as session:
        data = session.get(LibraryRecord, entry["id"]).data
        assert data["directory_intent"] and data["publish_stat"]
    target = storage.workspaces.require(data["workspace_id"]) / data["relative_key"]
    assert target.parent.is_dir() and not target.exists()
    if replace_directory:
        target.parent.rename(target.parent.with_name("previous-task-directory"))
        target.parent.mkdir()
        (target.parent / "external.txt").write_bytes(b"external")
    storage.close()
    restored = AstroPhotoRuntime.initialize(storage.root, {})
    try:
        state = restored.direct_imports.status(job["id"])
        if replace_directory:
            assert state["entries"][0]["error"] == "OBJECT_CONFLICT"
            assert not target.exists() and (target.parent / "external.txt").read_bytes() == b"external"
        else:
            assert state["copied"] == 1 and state["phase"] == "completed"
            assert target.read_bytes() == b"fit"
            with restored.db.session() as session:
                assert list(session.scalars(select(Asset.id))) == [entry["id"]]
    finally:
        restored.close()


def test_retry_only_failed_frame_and_recover_after_publish(host, monkeypatch):
    service = host.storage.direct_imports
    preview = service.preview(manifest(host.storage, [
        {"name": "Light.fit", "size_bytes": 3}, {"name": "Light2.fit", "size_bytes": 3},
    ]))
    job = service.start(preview["preview_id"], str(uuid4()))
    first, second = [e["id"] for e in job["entries"]]
    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        service.put(job["id"], first, 3, BytesIO(b"ab").read)
    failed = service.status(job["id"])
    assert failed["failed"] == 1 and failed["phase"] == "paused"
    service.put(job["id"], second, 3, BytesIO(b"two").read)
    with monkeypatch.context() as patch:
        def fail(*_):
            raise StorageError("DATABASE_INVALID")
        patch.setattr(host.storage.library, "finish_import", fail)
        with pytest.raises(StorageError, match="DATABASE_INVALID"):
            service.put(job["id"], first, 3, BytesIO(b"one").read)
    def no_read(_):
        raise AssertionError("durably published bytes must be reused")
    host.storage.close()
    restored = AstroPhotoRuntime.initialize(host.storage.root, {})
    try:
        restored.direct_imports.put(job["id"], first, 3, no_read)
        assert restored.direct_imports.status(job["id"])["phase"] == "completed"
        with restored.db.session() as session:
            locs = list(session.scalars(select(AssetLocation)))
            assert len(locs) == 2 and len({loc.relative_key for loc in locs}) == 2
            assert {resolve_managed(restored.workspaces, loc).read_bytes() for loc in locs} == {b"one", b"two"}
    finally:
        restored.close()


def test_paused_failure_releases_location_and_preserves_cancelled_errors(host, tmp_path):
    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        service.put(job["id"], entry["id"], 3, BytesIO(b"ab").read)
    receipt = storage.operations.recent_receipts()[0]
    assert receipt["phase"] == "paused"
    assert receipt["receipt"]["errors"] == [{"entry": 1, "code": "SOURCE_CHANGED"}]
    previous = storage.workspaces.get(entry["workspace_id"])
    storage.workspaces.register(str(tmp_path / "other"), "Other")
    impact = storage.workspace_removal_impact(previous.id, previous.revision)
    assert storage.remove_workspace(previous.id, previous.revision, impact["impact_revision"]) == {"removed": True}
    with pytest.raises(StorageError, match="DIRECT_IMPORT_REPLAN_REQUIRED"):
        service.put(job["id"], entry["id"], 3, BytesIO(b"abc").read)
    service.cancel(job["id"])
    receipt = storage.operations.recent_receipts()
    task = next(item for item in receipt if item["operation_id"] == job["id"])
    assert task["phase"] == "cancelled"
    assert task["receipt"]["errors"] == [{"entry": 1, "code": "DIRECT_IMPORT_REPLAN_REQUIRED"}]


def test_missing_publication_checkpoint_restages_from_the_browser(host):
    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    with storage.db.session() as session:
        row = session.get(LibraryRecord, entry["id"])
        row.data = {**row.data, "writing": True, "publish_stat": [3, 0, 0, 0]}
    service.put(job["id"], entry["id"], 3, BytesIO(b"abc").read)
    assert storage.assets.resolve_asset(entry["id"]).read_bytes() == b"abc"
    assert service.status(job["id"])["phase"] == "completed"


@pytest.mark.parametrize(("component", "method", "code"), [
    ("capacity", "recheck", "INSUFFICIENT_DISK_SPACE"),
    ("library", "finish_import", "LIBRARY_RECORD_NOT_FOUND"),
])
def test_rejected_publication_releases_owned_bytes(host, monkeypatch, component, method, code):
    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    root = storage.workspaces.require(entry["workspace_id"])
    with storage.db.session() as session:
        key = session.get(LibraryRecord, entry["id"]).data["relative_key"]

    def reject(*_):
        raise StorageError(code)

    monkeypatch.setattr(getattr(storage, component), method, reject)
    with pytest.raises(StorageError, match=code):
        service.put(job["id"], entry["id"], 3, BytesIO(b"abc").read)
    assert not list((root / ".staging").iterdir())
    assert not (root / key).exists()
    with storage.db.session() as session:
        entry_data = session.get(LibraryRecord, entry["id"]).data
        assert not entry_data.get("writing") and not entry_data.get("publish_stat")
        assert session.get(Asset, entry["id"]) is None


@pytest.mark.parametrize("registered", [False, True], ids=["filesystem", "missing-registered-file"])
def test_path_conflicts_release_stage_without_touching_other_assets(host, registered):
    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    root = storage.workspaces.require(entry["workspace_id"])
    with storage.db.session() as session:
        row = session.get(LibraryRecord, entry["id"])
        key = row.data["relative_key"]
        if registered:
            other_id = str(uuid4())
            session.add(Asset(id=other_id, name="other.fit", size_bytes=3, mtime_ns=0))
            session.flush()
            session.add(AssetLocation(id=other_id, asset_id=other_id,                                       workspace_id=entry["workspace_id"], relative_key=key))
    destination = root / key
    if not registered:
        destination.parent.mkdir(parents=True)
        destination.write_bytes(b"other bytes")
    with pytest.raises(StorageError, match="OBJECT_CONFLICT"):
        service.put(job["id"], entry["id"], 3, BytesIO(b"abc").read)
    assert not list((root / ".staging").iterdir())
    with storage.db.session() as session:
        entry_data = session.get(LibraryRecord, entry["id"]).data
        assert not entry_data.get("writing") and not entry_data.get("publish_stat")
        assert session.get(Asset, entry["id"]) is None
    if registered:
        assert not destination.exists()
    else:
        assert destination.read_bytes() == b"other bytes"


def test_direct_import_recovery_does_not_hide_internal_error(host, monkeypatch):
    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{'name': 'interrupted.fit', 'size_bytes': 10}]))
    job = service.start(preview['preview_id'], str(uuid4()))
    entry = job['entries'][0]
    with storage.db.session(transaction='write') as session:
        row = session.get(LibraryRecord, entry['id'])
        row.data = {**row.data, 'writing': True}
    def fail(*_args):
        raise StorageError('INTERNAL_STORAGE_ERROR')
    monkeypatch.setattr(service, '_recoverable_bytes', fail)
    with pytest.raises(StorageError) as error:
        service.recover()
    assert error.value.code == 'INTERNAL_STORAGE_ERROR'
    with storage.db.session(transaction='read') as session:
        data = session.get(LibraryRecord, entry['id']).data
        assert data['writing'] is True and data['status'] != 'failed'


def test_direct_import_recovery_records_unavailable_workspace(host, monkeypatch):
    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{'name': 'interrupted.fit', 'size_bytes': 10}]))
    job = service.start(preview['preview_id'], str(uuid4()))
    entry = job['entries'][0]
    with storage.db.session(transaction='write') as session:
        row = session.get(LibraryRecord, entry['id'])
        row.data = {**row.data, 'writing': True}
    def offline(*_args):
        raise StorageError('WORKSPACE_OFFLINE')
    monkeypatch.setattr(service, '_recoverable_bytes', offline)
    service.recover()
    with storage.db.session(transaction='read') as session:
        data = session.get(LibraryRecord, entry['id']).data
        assert data['writing'] is True and data['status'] == 'failed' and data['error'] == 'WORKSPACE_OFFLINE'


def test_direct_import_cancel_recovery_preserves_unfinished_state_on_internal_error(host, monkeypatch):
    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{'name': 'cancel.fit', 'size_bytes': 3}]))
    job = service.start(preview['preview_id'], str(uuid4()))
    entry = job['entries'][0]
    with storage.db.session(transaction='write') as session:
        row = session.get(LibraryRecord, entry['id'])
        row.data = {**row.data, 'writing': True}
    def fail(*_args, **_kwargs):
        raise StorageError('INTERNAL_STORAGE_ERROR')
    monkeypatch.setattr(service, '_clear_write', fail)
    with pytest.raises(StorageError) as error:
        service.cancel(job['id'])
    assert error.value.code == 'INTERNAL_STORAGE_ERROR'
    with storage.db.session(transaction='read') as session:
        data = session.get(LibraryRecord, job['id']).data
        assert data['phase'] == 'importing' and data['cancel_requested'] is True
    with pytest.raises(StorageError) as error:
        service.recover()
    assert error.value.code == 'INTERNAL_STORAGE_ERROR'


@pytest.mark.parametrize("already_cancelled", [False, True])
def test_startup_reconciles_partial_stage_and_interrupted_cancel(host, already_cancelled):
    from astrophoto.assets.direct_imports.service import identity

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "interrupted.fit", "size_bytes": 10}]))
    interrupted = service.start(preview["preview_id"], str(uuid4()))
    preview = service.preview(manifest(storage, [{"name": "cancelled.fit", "size_bytes": 10}]))
    cancelling = service.start(preview["preview_id"], str(uuid4()))
    root = storage.workspaces.require(interrupted["entries"][0]["workspace_id"])
    with storage.db.session() as session:
        for job in (interrupted, cancelling):
            entry_id = job["entries"][0]["id"]
            row = session.get(LibraryRecord, entry_id)
            row.data = {**row.data, "writing": True}
            stage = root / ".staging" / f"direct-{entry_id}.part"
            stage.write_bytes(b"ab" if job is interrupted else b"1234567890")
            if job is cancelling and already_cancelled:
                row.data = {**row.data, "publish_stat": identity(stage)}
        row = session.get(LibraryRecord, cancelling["id"])
        row.data = {**row.data, "cancel_requested": True,
                    "phase": "cancelled" if already_cancelled else "importing"}
    storage.close()
    restored = AstroPhotoRuntime.initialize(storage.root, {})
    try:
        assert not list((root / ".staging").iterdir())
        task = restored.direct_imports.status(interrupted["id"])
        assert task["phase"] == "paused" and task["pending"] == 1
        assert restored.direct_imports.status(cancelling["id"])["phase"] == "cancelled"
    finally:
        restored.close()

def test_parallel_writes_and_reassignment_keep_order(host, tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from astrophoto.storage import import_planner

    storage = host.storage
    second = storage.workspaces.register(str(tmp_path / "w"), "secondary")["id"]
    first = storage.initial_workspace_id
    monkeypatch.setattr(import_planner, "volume_identity", lambda root: root.name)
    monkeypatch.setattr(import_planner, "_physical_disks", lambda root, volume: {volume})
    manifest = payload(storage, [{"name": f"f{i}.fit", "size_bytes": 1} for i in range(4)],
                       parallel=True, workspace_ids=[first, second])
    manifest["attributes"] = {}
    service = storage.direct_imports
    preview = service.preview(PreviewRequest.model_validate(manifest))
    assert len(preview["workspaces"]) == 2
    job = service.start(preview["preview_id"], str(uuid4()))
    a, b, c, d = job["entries"]
    barrier = Barrier(2)

    def write(frame):
        source = BytesIO(b"x")
        def read(size):
            if not source.tell():
                barrier.wait(timeout=10)
            return source.read(size)
        return service.put(job["id"], frame["id"], 1, read)

    with ThreadPoolExecutor(2) as pool:
        written = list(pool.map(write, (a, b)))
    assert {file["workspace_id"] for file in written} == {first, second}
    with pytest.raises(StorageError, match="SOURCE_CHANGED"):
        service.put(job["id"], c["id"], 1, BytesIO(b"").read)
    other = second if c["workspace_id"] == first else first
    assert service.put(job["id"], c["id"], 1, BytesIO(b"y").read, other)["workspace_id"] == other
    service.put(job["id"], d["id"], 1, BytesIO(b"z").read)
    assert service.status(job["id"])["copied"] == 4
    assert [entry["id"] for entry in service.status(job["id"])["entries"]] == [a["id"], b["id"], c["id"], d["id"]]

def test_cancel_releases_a_stalled_browser_stream(host):
    from types import SimpleNamespace

    from astrophoto.assets.direct_imports.routes import put_file

    async def run():
        storage = host.storage
        service = storage.direct_imports
        preview = service.preview(manifest(storage, [{"name": "stalled.fit", "size_bytes": 3}]))
        job = service.start(preview["preview_id"], str(uuid4()))
        entry = job["entries"][0]
        waiting = asyncio.Event()

        async def read(_size):
            waiting.set()
            await asyncio.Event().wait()
        call = SimpleNamespace(path=UploadPath(id=job["id"], entry_id=entry["id"]), query=UploadQuery())
        request = SimpleNamespace(content_length=3, content=SimpleNamespace(read=read))
        uploading = asyncio.create_task(put_file(storage, call, request))
        await asyncio.wait_for(waiting.wait(), timeout=10)
        stopped = await asyncio.wait_for(asyncio.to_thread(service.cancel, job["id"]), timeout=8)
        assert stopped["phase"] == "cancelled" and not stopped["copied"]
        with pytest.raises(StorageError, match="OPERATION_CANCELLED"):
            await uploading
        root = storage.workspaces.require(entry["workspace_id"])
        assert not list((root / ".staging").glob("direct-*.part"))

    asyncio.run(run())


def test_abandoned_browser_stream_pauses_and_releases_staging(host, monkeypatch):
    from types import SimpleNamespace

    from astrophoto.assets.direct_imports import routes as direct_import

    monkeypatch.setattr(direct_import, "BODY_IDLE_TIMEOUT", 0.01)

    async def run():
        storage = host.storage
        service = storage.direct_imports
        preview = service.preview(manifest(storage, [{"name": "stalled.fit", "size_bytes": 3}]))
        job = service.start(preview["preview_id"], str(uuid4()))
        entry = job["entries"][0]

        async def read(_size):
            await asyncio.Event().wait()

        call = SimpleNamespace(path=UploadPath(id=job["id"], entry_id=entry["id"]), query=UploadQuery())
        request = SimpleNamespace(content_length=3, content=SimpleNamespace(read=read))
        with pytest.raises(StorageError, match="SOURCE_UNREADABLE"):
            await asyncio.wait_for(direct_import.put_file(storage, call, request), timeout=5)
        task = service.status(job["id"])
        assert task["phase"] == "paused" and task["failed"] == 1
        root = storage.workspaces.require(entry["workspace_id"])
        assert not list((root / ".staging").iterdir())

    asyncio.run(run())


def test_cancel_finishes_after_its_location_was_removed(host, monkeypatch):
    import errno

    from sqlalchemy import delete

    from astrophoto.assets.direct_imports import service as direct_import_module
    from astrophoto.database.models import StorageLocation

    storage = host.storage
    service = storage.direct_imports
    preview = service.preview(manifest(storage, [{"name": "frame.fit", "size_bytes": 3}]))
    job = service.start(preview["preview_id"], str(uuid4()))
    entry = job["entries"][0]
    original_publish = direct_import_module.publish_object

    def refuse_publish(source, destination):
        raise OSError(errno.EXDEV, "cross-device link")

    monkeypatch.setattr(direct_import_module, "publish_object", refuse_publish)
    with pytest.raises(StorageError, match="FILE_COPY_FAILED"):
        service.put(job["id"], entry["id"], 3, BytesIO(b"abc").read)
    monkeypatch.setattr(direct_import_module, "publish_object", original_publish)
    with storage.db.session(transaction="write") as session:
        data = session.get(LibraryRecord, entry["id"]).data
        assert data["writing"] and data["publish_stat"]
        # Simulate the registration disappearing while the write intent is still durable.
        session.execute(delete(StorageLocation).where(StorageLocation.id == entry["workspace_id"]))
    receipt = service.cancel(job["id"])
    assert receipt["phase"] == "cancelled"
    with storage.db.session() as session:
        data = session.get(LibraryRecord, entry["id"]).data
        assert "writing" not in data and "publish_stat" not in data


def test_preview_expiry_and_revision_conflict_leave_no_job(host):
    """TC-118: both invalidation paths reject before creating a job or asset."""
    service = host.storage.direct_imports
    files = [{"name": "frame.fit", "size_bytes": 3}]
    preview = service.preview(manifest(host.storage, files))
    with host.storage.db.session(transaction="write") as session:
        row = session.get(LibraryRecord, preview["preview_id"])
        row.data = {**row.data, "expires": 0.0}
    with pytest.raises(StorageError) as expired:
        service.start(preview["preview_id"], str(uuid4()))
    assert expired.value.code == "PREVIEW_EXPIRED"

    fresh = service.preview(manifest(host.storage, files))
    host.storage.update_settings(host.storage.snapshot("test")["settings_revision"], cache=19)
    with pytest.raises(StorageError) as stale:
        service.start(fresh["preview_id"], str(uuid4()))
    assert stale.value.code == "REVISION_CONFLICT"

    with host.storage.db.session() as session:
        assert list(session.scalars(select(Asset))) == []
        assert list(session.scalars(select(LibraryRecord).where(LibraryRecord.kind == JOB))) == []


@pytest.mark.parametrize(("key", "damage"), [
    ("catalog_request", "unknown_field"), ("catalog_request", "missing"), ("catalog_request", "null"),
    ("catalog", "empty"), ("catalog", "null"), ("catalog", "missing"),
])
def test_damaged_saved_catalog_cannot_start_direct_job(host, key, damage):
    storage = host.storage
    request = PreviewRequest.model_validate({
        "settings_revision": storage.snapshot("test")["settings_revision"],
        "files": [{"name": "one.fit", "size_bytes": 3}],
        "catalog": {"kind": "subframe_collection", "name": "Light"},
    })
    preview_id = storage.direct_imports.preview(request)["preview_id"]
    root = storage.workspaces.require(storage.initial_workspace_id)
    before = set(root.rglob("*"))
    with storage.db.session(transaction="write") as session:
        row = session.get(LibraryRecord, preview_id)
        plan = dict(row.data)
        if damage == "unknown_field":
            plan[key] = {**plan[key], "unexpected": True}
        elif damage == "missing":
            del plan[key]
        else:
            plan[key] = {} if damage == "empty" else None
        row.data = plan

    with pytest.raises(StorageError) as failure:
        storage.direct_imports.start(preview_id, str(uuid4()))
    assert failure.value.code == "RECOVERY_REQUIRED"
    with storage.db.session(transaction="read") as session:
        assert session.get(LibraryRecord, preview_id).kind == PREVIEW
        assert session.scalar(select(LibraryRecord.id).where(LibraryRecord.kind.in_((JOB, ENTRY, "import_group")))) is None
        assert session.scalar(select(Asset.id)) is None
    assert set(root.rglob("*")) == before


def test_direct_catalog_preview_detects_changed_equipment_snapshot(host):
    from astrophoto.equipment.trains.schemas import CreateTrain, PatchTrain

    storage = host.storage
    train = storage.optical_trains.create_train(CreateTrain(name="A"))
    request = PreviewRequest.model_validate({
        "settings_revision": storage.snapshot("test")["settings_revision"],
        "files": [{"name": "one.fit", "size_bytes": 3}],
        "catalog": {"kind": "video", "name": "Video", "equipment_train_id": train["id"]},
    })
    preview_id = storage.direct_imports.preview(request)["preview_id"]
    storage.optical_trains.update_train(train["id"], PatchTrain(name="B"))
    with pytest.raises(StorageError) as stale:
        storage.direct_imports.start(preview_id, str(uuid4()))
    assert stale.value.code == "REVISION_CONFLICT"
    with storage.db.session(transaction="read") as session:
        assert session.get(LibraryRecord, preview_id).kind == PREVIEW
