import asyncio
import json
from pathlib import Path
import sys
from threading import Lock
from types import ModuleType, SimpleNamespace

import pytest


def test_background_command_options():
    from astrophoto_software.siril.nodes.background import background_command

    single = background_command("Polynomial", 1, 20, 0, 0.5, True)
    batch = background_command("RBF", 2, 20, 1, 0.25, False, batch=True)
    assert single == "subsky 1 -samples=20 -tolerance=0 -dither"
    assert batch == "seqsubsky src_ -rbf -samples=20 -tolerance=1 -smooth=0.25 -nodither"
    assert "-smooth" not in single
    with pytest.raises(Exception):
        background_command("Polynomial", 5, 20, 1, 0.5, True)


def test_background_node_routes_modes_and_rejects_conflicting_inputs(extension, monkeypatch):
    management = ModuleType("comfy.model_management")
    management.throw_exception_if_processing_interrupted = lambda: None
    monkeypatch.setitem(sys.modules, "comfy", ModuleType("comfy"))
    monkeypatch.setitem(sys.modules, "comfy.model_management", management)
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    node = next(n for n in asyncio.run(plugin.get_node_list()) if n.define_schema().node_id == "AstroPhotoSiril_background")
    schema = node.define_schema()
    actual = {"inputs": [[item.id, item.io_type, {k: v for k, v in item.options.items() if k not in {"display_name", "tooltip"}}] for item in schema.inputs],
              "outputs": [[item.id, item.io_type] for item in schema.outputs]}
    expected = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "siril_schema.json").read_text(encoding="utf-8"))
    assert actual == expected[schema.node_id]
    monkeypatch.setattr(node, "runtime", SimpleNamespace(storage=SimpleNamespace(formal_processing=Lock()), trusted_local=True,
                        processing_bundle=SimpleNamespace(software=object())))
    monkeypatch.setattr(node, "hidden", SimpleNamespace(extra_pnginfo={"workflow": {"id": "test-workflow"}}, unique_id="1"), raising=False)
    implementation = sys.modules[node.__module__]
    monkeypatch.setattr(implementation, "extract_background", lambda *args, **kwargs: ("result", {"total": 3, "failed": 1}) if args[3] else "result")
    assert node.execute(image_path="one.fit").result[0] == "result"
    output = node.execute(folder_path="frames")
    assert output.result[1] == "result"
    assert output.ui["astrophoto_batch"] == [{"total": 3, "failed": 1}]
    for source in ({}, {"image_path": "one.fit", "folder_path": "frames"}):
        with pytest.raises(implementation.errors.StorageError):
            node.execute(**source)
