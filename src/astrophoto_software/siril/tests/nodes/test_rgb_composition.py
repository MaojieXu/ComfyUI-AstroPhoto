import asyncio
import json
from pathlib import Path
import sys
from threading import Lock
from types import ModuleType, SimpleNamespace

import pytest


def test_rgb_composition_input_combinations(extension, monkeypatch):
    management = ModuleType('comfy.model_management')
    management.throw_exception_if_processing_interrupted = lambda: None
    monkeypatch.setitem(sys.modules, 'comfy', ModuleType('comfy'))
    monkeypatch.setitem(sys.modules, 'comfy.model_management', management)
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    node = next(item for item in asyncio.run(plugin.get_node_list()) if item.define_schema().node_id == 'AstroPhotoSiril_rgbcomp')
    monkeypatch.setattr(node, 'runtime', SimpleNamespace(storage=SimpleNamespace(formal_processing=Lock()), trusted_local=True,
                        processing_bundle=SimpleNamespace(software=object())))
    monkeypatch.setattr(node, 'hidden', SimpleNamespace(extra_pnginfo={"workflow": {"id": "test-workflow"}}, unique_id='1'), raising=False)
    schema = node.define_schema()
    actual = {'inputs': [[item.id, item.io_type, {k: v for k, v in item.options.items() if k not in {'display_name', 'tooltip'}}] for item in schema.inputs],
              'outputs': [[item.id, item.io_type] for item in schema.outputs]}
    snapshot = json.loads((Path(__file__).resolve().parents[1] / 'fixtures' / 'siril_schema.json').read_text(encoding='utf8'))
    assert actual == snapshot[schema.node_id]
    implementation = sys.modules[node.__module__]
    calls = []
    def fake_compose(*args, **kwargs):
        calls.append(kwargs)
        return 'result.fit'
    monkeypatch.setattr(implementation, 'compose_rgb', fake_compose)
    for values in ({'red': 'r', 'green': 'g', 'blue': 'b'},
                   {'red': 'r', 'green': 'g', 'blue': 'b', 'luminance': 'l'},
                   {'rgb': 'rgb', 'luminance': 'l', 'sum_exposure': False}):
        assert node.execute(**values).result == ('result.fit',)
        assert all(calls[-1][key] == value for key, value in values.items())


def test_rgb_composition_rejects_incomplete_and_conflicting_inputs():
    from astrophoto_software.siril.nodes.rgb_composition import compose_rgb
    from astrophoto.core.errors import StorageError
    for inputs in ({}, {'red': 'r', 'green': 'g'}, {'rgb': 'rgb'},
                   {'rgb': 'rgb', 'luminance': 'l', 'red': 'r'}):
        with pytest.raises(StorageError):
            compose_rgb(None, None, None, lambda: None, **inputs)
