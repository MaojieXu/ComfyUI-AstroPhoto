import json
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest


def test_registered_source_nodes_return_absolute_paths(extension, tmp_path, monkeypatch):
    import importlib

    package = "astrophoto"
    runtime_type = importlib.import_module(package + ".app").AstroPhotoRuntime
    models = importlib.import_module(package + ".database.models")
    catalog = importlib.import_module(package + ".database.catalog_models")
    errors = importlib.import_module(package + ".core.errors")
    runtime = runtime_type.initialize(tmp_path / "node-data", {})
    core = importlib.import_module("astrophoto.nodes.bundle")
    nodes = {cls.define_schema().node_id: cls for cls in core.node_types()}
    asset_node, collection_node = nodes["AstroPhotoFileSource"], nodes["AstroPhotoFolderSource"]
    lifecycle = SimpleNamespace(storage_request=lambda: nullcontext(runtime))
    for node in (asset_node, collection_node):
        monkeypatch.setattr(node, "runtime", SimpleNamespace(storage=runtime, trusted_local=True, lifecycle=lifecycle))
        monkeypatch.setattr(node, "hidden", SimpleNamespace(unique_id="1", extra_pnginfo={"workflow": {"id": "wf"}}),
                            raising=False)
    workspace = runtime.initial_workspace_id
    root = runtime.workspaces.require(workspace)
    paths = [root / "objects/images/first/first.ser", root / "objects/images/second/second.ser"]
    ids = [str(uuid4()), str(uuid4())]
    try:
        with runtime.db.session() as db:
            for path, asset_id in zip(paths, ids, strict=True):
                path.parent.mkdir(parents=True)
                path.write_bytes(b"test bytes, not decoded by AstroPhoto")
                db.add(models.Asset(id=asset_id, name=path.name, size_bytes=path.stat().st_size,
                                    mtime_ns=path.stat().st_mtime_ns))
                db.flush()
                db.add(models.AssetLocation(id=asset_id, asset_id=asset_id, workspace_id=workspace,
                                            relative_key=path.relative_to(root).as_posix()))
        assert asset_node.execute(source=ids[0]).result == (str(paths[0]),)
        folder = tmp_path / "frames"
        folder.mkdir()
        assert collection_node.execute(source=str(folder)).result == (str(folder),)
        group_id = str(uuid4())
        with runtime.db.session() as db:
            db.add(catalog.SubframeCollection(
                id=group_id, name="Managed frames",
                frame_type="light", calibration_state="unknown",
                created_at_utc="2026-11-28T00:00:00Z", updated_at_utc="2026-11-28T00:00:00Z",
            ))
            db.flush()
            managed_folder = root / "objects/subframes/frames"
            managed_folder.mkdir(parents=True)
            db.add(catalog.CollectionDirectory(workspace_id=workspace, relative_key="objects/subframes/frames", collection_id=group_id))
        assert collection_node.execute(source=group_id).result == (str(managed_folder),)
        assert asset_node.execute(source=str(paths[0])).result == (str(paths[0]),)
        paths[0].unlink()
        with pytest.raises(errors.StorageError, match="SOURCE_NOT_FOUND"):
            asset_node.execute(source=ids[0])
    finally:
        runtime.close()


def test_collect_node_passes_file_and_folder_paths(extension, monkeypatch, tmp_path):
    from pathlib import Path
    from astrophoto.app import AstroPhotoRuntime
    from astrophoto.nodes.bundle import node_types

    file = tmp_path / "one.fit"
    folder = tmp_path / "frames"
    file.write_bytes(b"first")
    folder.mkdir()
    (folder / "two.fit").write_bytes(b"second")
    (folder / "one.fit").write_bytes(b"third")
    (folder / "nested").mkdir()
    (folder / "nested/unused.fit").touch()
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {})
    lifecycle = SimpleNamespace(storage_request=lambda: nullcontext(storage))
    nodes = {cls.define_schema().node_id: cls for cls in node_types()}
    aggregate, single, multiple = (nodes["AstroPhoto" + name] for name in ("Aggregate", "ExtractFile", "ExtractFiles"))
    for index, node in enumerate((aggregate, single, multiple), 4):
        monkeypatch.setattr(node, "runtime", SimpleNamespace(storage=storage, lifecycle=lifecycle, trusted_local=True))
        monkeypatch.setattr(node, "hidden", SimpleNamespace(unique_id=str(index), extra_pnginfo={"workflow": {"id": "wf"}}),
                            raising=False)
    try:
        output, = aggregate.execute(files={"file0": str(file), "file1": str(file)}, folders={"folder0": str(folder)}).result
        assert {p.name: p.read_bytes() for p in Path(output).iterdir()} == {
            "one.fit": b"first", "two.fit": b"second", "one_2.fit": b"third"}
        assert single.execute(folder_path=output, selection="one.fit").result == (str(Path(output) / "one.fit"),)
        for names in ('["one.fit"]', '["one.fit","two.fit"]'):
            copied, = multiple.execute(folder_path=output, selection=names).result
            assert copied != output
            assert sorted(p.name for p in Path(copied).iterdir()) == json.loads(names)
        for filename in ("notes.txt", "catalog.json"):
            (folder / filename).write_text("metadata")
            with pytest.raises(Exception, match="INVALID_REQUEST.*resolve_selection/selection_requires_fits"):
                single.execute(folder_path=str(folder), selection=filename)
        mixed, = multiple.execute(folder_path=str(folder), selection='["one.fit","notes.txt","catalog.json"]').result
        assert {item.name for item in Path(mixed).iterdir()} == {"one.fit", "notes.txt", "catalog.json"}
        fresh, = aggregate.execute(files={"file0": str(file)}, folders={}).result
        assert fresh != output
        assert [p.name for p in Path(fresh).iterdir()] == ["one.fit"]
        with pytest.raises(Exception, match="SOURCE_NOT_FOUND|missing|exist"):
            aggregate.execute(files={"file0": str(tmp_path / "missing")}, folders={})
        assert (Path(fresh) / "one.fit").read_bytes() == file.read_bytes() == b"first"
    finally:
        storage.close()
