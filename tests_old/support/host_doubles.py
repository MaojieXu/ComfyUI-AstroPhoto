"""Shared fixtures: ComfyUI host doubles and the source path for child processes."""

import importlib.util
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest
from aiohttp import web

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session", autouse=True)
def source_path():
    """Keep one leading source root even when both test trees register this fixture."""
    src = str(ROOT / "src")
    previous = os.environ.get("PYTHONPATH")
    paths = previous.split(os.pathsep) if previous else []
    os.environ["PYTHONPATH"] = os.pathsep.join([src, *(path for path in paths if path != src)])
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("PYTHONPATH", None)
        else:
            os.environ["PYTHONPATH"] = previous


@pytest.fixture
def extension(monkeypatch, tmp_path):
    """Load the extension against a narrowed V3 host double."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    # Narrow V3 test double for the host APIs used by this test suite.
    # This does not stand in for a successful host API import/runtime test.
    class Input:
        def __init__(self, id, **_kwargs):
            self.id = id
            self.options = _kwargs

    class Output:
        def __init__(self, display_name=None, tooltip=None):
            self.display_name = display_name
            self.tooltip = tooltip
            self.io_type = "IMAGE"

    def custom(io_type):
        return SimpleNamespace(Input=type("CustomInput", (Input,), {"io_type": io_type}),
                               io_type=io_type,
                               Output=lambda **kwargs: SimpleNamespace(io_type=io_type, **kwargs))

    class MultiTypeInput(Input):
        def __init__(self, id, types, **kwargs):
            super().__init__(id, **kwargs)
            self.types = types
            self.io_type = ",".join(port.io_type for port in types)

    class NodeOutput:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.result = args or None
            self.ui = kwargs.get("ui")
            self.expand = kwargs.get("expand")
            self.block_execution = kwargs.get("block_execution")

    latest = ModuleType("comfy_api.latest")
    latest.ComfyExtension = type("ComfyExtension", (), {})
    async def register_provider(provider):
        state.providers.append(provider)
        state.cache_provider = provider

    async def unregister_provider(provider):
        state.providers.remove(provider)
        state.cache_provider = state.providers[-1] if state.providers else None

    latest.ComfyAPISync = lambda: SimpleNamespace(execution=SimpleNamespace(set_progress=lambda *_: None))
    latest.ComfyAPI = lambda: SimpleNamespace(caching=SimpleNamespace(
        CacheProvider=object, register_provider=register_provider, unregister_provider=unregister_provider))
    latest.io = SimpleNamespace(ComfyNode=type("ComfyNode", (), {}), Schema=SimpleNamespace,
                                Custom=custom, Image=SimpleNamespace(Output=Output), NodeOutput=NodeOutput,
                                MultiType=SimpleNamespace(Input=MultiTypeInput),
                                NumberDisplay=SimpleNamespace(number="number", slider="slider"),
                                Float=custom("FLOAT"), Int=custom("INT"), Boolean=custom("BOOLEAN"), String=custom("STRING"), Combo=custom("COMBO"), AnyType=custom("*"),
                                Autogrow=SimpleNamespace(Input=Input, TemplatePrefix=lambda *args, **kwargs: None),
                                Hidden=SimpleNamespace(unique_id="UNIQUE_ID", extra_pnginfo="EXTRA_PNGINFO"))
    management = ModuleType("comfy.model_management")
    management.throw_exception_if_processing_interrupted = lambda: None
    monkeypatch.setitem(sys.modules, "comfy", ModuleType("comfy"))
    monkeypatch.setitem(sys.modules, "comfy.model_management", management)
    monkeypatch.setitem(sys.modules, "comfy_api", ModuleType("comfy_api"))
    monkeypatch.setitem(sys.modules, "comfy_api.latest", latest)
    # The extension module may survive a previous fixture's host import.
    if "astrophoto.host.extension" in sys.modules:
        monkeypatch.setattr(sys.modules["astrophoto.host.extension"], "ComfyAPI", latest.ComfyAPI)
    execution = ModuleType("comfy_execution")
    execution.__path__ = []
    graph_utils = ModuleType("comfy_execution.graph_utils")
    graph_utils.ExecutionBlocker = lambda message: SimpleNamespace(message=message)
    monkeypatch.setitem(sys.modules, "comfy_execution", execution)
    monkeypatch.setitem(sys.modules, "comfy_execution.graph_utils", graph_utils)
    folder_paths = ModuleType("folder_paths")
    host_nodes = ModuleType("nodes")
    state = SimpleNamespace(image=object(), mask=object(), calls=[], path=str(tmp_path / "drawing.png"), providers=[])

    def resolve(path):
        state.calls.append(("resolve", path))
        return state.path

    class LoadImage:
        def load_image(self, image):
            state.calls.append(("load", image))
            return state.image, state.mask

    folder_paths.get_annotated_filepath = resolve
    folder_paths.get_temp_directory = lambda: str(tmp_path / "temp")
    folder_paths.get_system_user_directory = lambda name: str(home / "user" / ("__" + name))
    host_nodes.LoadImage = LoadImage
    host_nodes.NODE_CLASS_MAPPINGS = {}
    server = ModuleType("server")
    routes = web.RouteTableDef()
    server.PromptServer = SimpleNamespace(instance=SimpleNamespace(routes=routes))
    monkeypatch.setitem(sys.modules, "server", server)
    monkeypatch.setitem(sys.modules, "folder_paths", folder_paths)
    monkeypatch.setitem(sys.modules, "nodes", host_nodes)
    root = ROOT
    name = "astrophoto_extension_test"
    spec = importlib.util.spec_from_file_location(name, root / "__init__.py", submodule_search_locations=[str(root)])
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    try:
        spec.loader.exec_module(module)
        yield SimpleNamespace(module=module, host=state, root=root, routes=routes, registry=host_nodes.NODE_CLASS_MAPPINGS,
                              home=home)
    finally:
        for route in routes:
            runtime = getattr(route.handler, "astrophoto_runtime", None)
            if runtime is not None:
                runtime.lifecycle.close()
                runtime.runlog.close()
        # Child modules otherwise retain the previous test's mocked host imports.
        for key in list(sys.modules):
            if key.startswith(name + "."):
                del sys.modules[key]
