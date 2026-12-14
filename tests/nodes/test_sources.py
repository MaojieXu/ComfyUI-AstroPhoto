from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest


def test_registered_source_nodes_return_absolute_paths(extension, tmp_path):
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
    asset_node.runtime = collection_node.runtime = SimpleNamespace(storage=runtime, trusted_local=True, lifecycle=lifecycle)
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
        assert collection_node.execute(str(folder)).result == (str(folder),)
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
        assert collection_node.execute(group_id).result == (str(managed_folder),)
        assert asset_node.execute(source=str(paths[0])).result == (str(paths[0]),)
        paths[0].unlink()
        with pytest.raises(errors.StorageError, match="SOURCE_NOT_FOUND"):
            asset_node.execute(source=ids[0])
    finally:
        runtime.close()


def test_collect_node_passes_file_and_folder_paths(extension, monkeypatch, tmp_path):
    import sys
    from types import ModuleType

    file = tmp_path / "one.fit"
    folder = tmp_path / "frames"
    from threading import Event, Lock
    from astrophoto.storage.node_results import NodeResultStore
    from astrophoto.nodes.bundle import node_types

    file.write_bytes(b"first")
    folder.mkdir()
    (folder / "two.fit").write_bytes(b"second")
    storage = SimpleNamespace(closing=Event(), formal_processing=Lock(), node_results=NodeResultStore(tmp_path))
    node = node_types()[2]
    monkeypatch.setattr(node, "runtime", SimpleNamespace(storage=storage, trusted_local=True))
    monkeypatch.setattr(node, "hidden", SimpleNamespace(unique_id="4", extra_pnginfo={"workflow": {"id": "wf"}}), raising=False)
    management = ModuleType("comfy.model_management")
    management.throw_exception_if_processing_interrupted = lambda: None
    monkeypatch.setitem(sys.modules, "comfy", ModuleType("comfy"))
    monkeypatch.setitem(sys.modules, "comfy.model_management", management)
    monkeypatch.setattr(sys.modules["comfy_api.latest"], "ComfyAPISync",
                        lambda: SimpleNamespace(execution=SimpleNamespace(set_progress=lambda *_: None)), raising=False)
    from pathlib import Path
    output = Path(node.execute({"file0": str(file)}, {"folder0": str(folder)}).result[0])
    assert (output / "one.fit").read_bytes() == b"first"
    assert (output / "two.fit").read_bytes() == b"second"
    assert "runtime/cache/wf-wf/node-4" in output.as_posix()
    output2 = Path(node.execute({"file0": str(file)}, {}).result[0])
    assert output2 == output
    assert sorted(p.name for p in output.iterdir()) == ["one.fit"]
    with pytest.raises(Exception):
        node.execute({"file0": str(tmp_path / "missing")}, {})
    assert (output / "one.fit").read_bytes() == b"first"

    extract = node_types()[3]
    monkeypatch.setattr(extract, "runtime", SimpleNamespace(storage=storage, trusted_local=True))
    monkeypatch.setattr(extract, "hidden", SimpleNamespace(unique_id="5", extra_pnginfo={"workflow": {"id": "wf"}}), raising=False)
    single, result_folder = extract.execute(str(output), '["one.fit"]').result
    assert Path(single).read_bytes() == b"first"
    assert Path(single).parent == Path(result_folder)
    output = Path(node.execute({"file0": str(file)}, {"folder0": str(folder)}).result[0])
    single, result_folder = extract.execute(str(output), '["one.fit", "two.fit"]').result
    assert single.message is None
    assert sorted(p.name for p in Path(result_folder).iterdir()) == ["one.fit", "two.fit"]
    with pytest.raises(Exception):
        extract.execute(str(output), '["../other.fit"]')
