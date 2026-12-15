import shutil
import zipfile
import subprocess
import sys
import re
import tomllib
from urllib.parse import urljoin

import pytest
from packaging.requirements import Requirement

from scripts.release import ROOT, build_registry, check_registry, check_versions, registry_files


@pytest.fixture(scope="module")
def shared_registry(tmp_path_factory):
    return build_registry(tmp_path_factory.mktemp("registry") / "registry.zip")


def test_local_observation_data_is_excluded_from_registry_and_git():
    from pathspec import PathSpec

    for ignore in (".comfyignore", ".gitignore"):
        spec = PathSpec.from_lines("gitwildmatch", (ROOT / ignore).read_text(encoding="utf-8").splitlines())
        assert spec.match_file("测试数据/observation/frame.fit")
    assert not any(name.startswith("测试数据/") for name in registry_files())


@pytest.mark.parametrize("leak", ["mcp/src/leaked.py", "tests/mcp/leaked.py", "src/leaked.py",
                                  "src/astrophoto/databases/assets.db", "src/frontend/src/leaked.py",
                                  "src/astrophoto/.astrophoto/config/settings.json",
                                  "src/astrophoto_software/siril/tests/units/test_leak.py",
                                  "src/astrophoto_software/test/bundle.py",
                                  "src/astrophoto_plugin/bundle.py"])
def test_registry_archive(tmp_path, leak, shared_registry):
    files = registry_files()
    assert not any(name.startswith(("reference/", "src/frontend/", "tests/", "benchmark/",
                                    "src/astrophoto_software/siril/tests/")) for name in files)
    archive = tmp_path / "registry.zip"
    shutil.copy2(shared_registry, archive)
    names = check_registry(archive, check_versions())
    assert not any(name.startswith("src/astrophoto_software/test/") for name in names)
    assert "src/astrophoto/mcp/server.py" in names
    assert "src/astrophoto/mcp/skills/astrophoto-management/SKILL.md" in names
    assert "locales/zh/main.json" in names
    with zipfile.ZipFile(archive, "a") as package:
        package.writestr(leak, "")
    with pytest.raises(ValueError, match="Unexpected Registry"):
        check_registry(archive, check_versions())


@pytest.mark.parametrize("module", ["definition", "components", "registry", "comfy",
                                    "execution/context", "execution/executor", "execution/batch"])
def test_registry_requires_node_runtime(tmp_path, shared_registry, module):
    target = f"src/astrophoto/workflow/{module}.py"
    archive = tmp_path / "missing.zip"
    with zipfile.ZipFile(shared_registry) as source, zipfile.ZipFile(archive, "w") as output:
        assert target in source.namelist()
        for name in source.namelist():
            if name != target:
                output.writestr(name, source.read(name))
    with pytest.raises(ValueError, match=target):
        check_registry(archive, check_versions())


def test_registry_loads_library_http_and_declares_its_validator(tmp_path, shared_registry):
    archive = shared_registry
    installed = tmp_path / "installed"
    with zipfile.ZipFile(archive) as package:
        package.extractall(installed)
    project = tomllib.loads((installed / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    validator, = [dep for dep in project["dependencies"] if Requirement(dep).name == "pydantic"]
    assert validator in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert (installed / "requirements.txt").read_text(encoding="utf-8").splitlines() == project["dependencies"]
    assert {"fastmcp", "httpx", "mcp-types", "psutil", "uvicorn"} <= {Requirement(dep).name for dep in project["dependencies"]}

    # Isolate sys.path so imports only succeed if the built Registry ships the modules.
    smoke = """
import sys
import importlib.metadata
from pathlib import Path
from types import SimpleNamespace

from aiohttp.web import RouteTableDef

installed = Path(sys.argv[1])
sys.path.insert(0, str(installed))
sys.path.insert(0, str(installed / "src"))
original_version = importlib.metadata.version
def reject_old_distribution(name):
    if name == "astrophoto-mcp":
        raise importlib.metadata.PackageNotFoundError(name)
    return original_version(name)
importlib.metadata.version = reject_old_distribution
import astrophoto.mcp.server
assert astrophoto.mcp.__version__ == __import__("tomllib").loads((installed / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
assert Path(astrophoto.mcp.server.__file__).is_relative_to(installed)

# Construct the shipped HTTP app without independent package metadata.
from astrophoto.mcp.runtime.connections import ConnectionRegistry
assert astrophoto.mcp.server.create_http_app("http://127.0.0.1:8188", ConnectionRegistry())
import asyncio
import astrophoto.host.services
from fastmcp import Client

assert Path(astrophoto.host.services.__file__).is_relative_to(installed)
assert not (installed / "src/astrophoto/mcp/api/http.py").exists()
assert not (installed / "src/astrophoto/mcp/api/status.py").exists()

async def discover():
    async with Client(astrophoto.mcp.server.create_server("http://127.0.0.1:1")) as client:
        assert {item.name for item in await client.list_tools()} == {
            "usage_guide", "list_tool_categories", "list_category_tools", "call_tool"}
        categories = (await client.call_tool("list_tool_categories", {})).data["categories"]
        assert len(categories) == 5
        names = set()
        for category in categories:
            page = await client.call_tool("list_category_tools", {"category": category["name"]})
            names.update(item["name"] for item in page.data["tools"])
        assert len(names) == 69
        assert {"node_preview", "node_decide", "node_compare"} <= names
        assert not names.intersection({"canvas_apply", "node_input_inspect"})
        assert {"equipment_update", "equipment_group_update"} <= names

asyncio.run(discover())
from astrophoto.api import routes
from astrophoto.storage import runtime

assert Path(routes.__file__).is_relative_to(installed)
assert Path(runtime.__file__).is_relative_to(installed)
table = RouteTableDef()
routes.register_routes(table, SimpleNamespace(processing_bundle=None, mcp=None))
registered = {(item.method, item.path) for item in table}
assert ('POST', '/astrophoto/v1/library/direct-imports') in registered
assert {('POST', '/astrophoto/v1/equipment'), ('DELETE', '/astrophoto/v1/equipment/{id}')} <= registered
assert ('PATCH', '/astrophoto/v1/equipment/{id}') in registered
assert ('PATCH', '/astrophoto/v1/optical-trains/{id}') in registered
assert ('POST', '/astrophoto/v1/catalog/{resource}/{id}/edit-preview') in registered
"""
    subprocess.run([sys.executable, "-I", "-c", smoke, str(installed)], cwd=tmp_path, check=True)


def test_built_frontend_external_urls_preserve_proxy_prefix():
    source = (ROOT / "js/main.js").read_text(encoding="utf-8")
    imports = re.findall(r'\bimport\s*\{[^}]+\}\s*from\s*"([^"]+)"', source)
    assert set(imports) == {"../../scripts/app.js"}
    for url in imports:
        assert urljoin("http://comfy.test/proxy/extensions/ComfyUI_AstroPhoto/main.js", url).startswith("http://comfy.test/proxy/scripts/")


# The Registry ships the source tree under `src/`, so the release filter and the
# public/bundle direction need a regression check.


def test_registry_archive_ships_core_siril_and_node_components_runtime(tmp_path, shared_registry):
    from astrophoto.nodes.registry import NODE_DEFINITIONS as CORE_DEFINITIONS
    from astrophoto_software.siril.registry import NODE_DEFINITIONS

    files = registry_files()
    shipped = {name for name in files if name.startswith(("src/astrophoto/nodes/", "src/astrophoto_software/"))}
    expected = {
        "src/astrophoto/nodes/__init__.py",
        "src/astrophoto/nodes/bundle.py",
        "src/astrophoto/nodes/_dependencies.py",
        "src/astrophoto/nodes/registry.py",
        "src/astrophoto_software/siril/__init__.py",
        "src/astrophoto_software/siril/_dependencies.py",
        "src/astrophoto_software/siril/bundle.py",
        "src/astrophoto_software/siril/command_table.py",
        "src/astrophoto_software/siril/command_presentation.py",
        "src/astrophoto_software/siril/commands.py",
        "src/astrophoto_software/siril/node.py",
        "src/astrophoto_software/siril/node_definition.py",
        "src/astrophoto_software/siril/registry.py",
        "src/astrophoto_software/siril/previews.py",
        "src/astrophoto_software/siril/processing.py",
        "src/astrophoto_software/siril/routes.py",
        "src/astrophoto_software/siril/software.py",
        "src/astrophoto_software/siril/cli.py",
        "src/astrophoto_software/siril/schemas.py",
        "src/astrophoto_software/siril/preview_routes.py",
        "src/astrophoto_software/siril/nodes/__init__.py",
    }
    expected.update("src/" + definition.load.__module__.replace(".", "/") + ".py" for definition in NODE_DEFINITIONS)
    expected.update("src/" + definition.backend.__module__.replace(".", "/") + ".py" for definition in CORE_DEFINITIONS)
    assert expected <= shipped
    assert {
        "src/astrophoto/workflow/node_definition.py",
        "src/astrophoto/workflow/preview/definition.py",
        "src/astrophoto/host/scientific_node.py",
    }.issubset(files)
    for filename in shipped - {name for name in expected if not name.startswith("src/astrophoto_software/siril/")}:
        assert filename.startswith("src/astrophoto_software/siril/"), filename
        module = filename.removeprefix("src/astrophoto_software/siril/")
        assert ("/" not in module or module.startswith("nodes/") and module.count("/") == 1) and module.endswith(".py") and not module.rsplit("/", 1)[-1].startswith("test_"), filename
    assert not [name for name in files if name.startswith("src/astrophoto_software/siril/frontend")]

    archive = tmp_path / "registry.zip"
    shutil.copy2(shared_registry, archive)
    names = set(check_registry(archive, check_versions()))
    assert expected <= names
    assert not any(name.startswith("nodes/") for name in names)
    with zipfile.ZipFile(archive, "a") as package:
        package.writestr("src/astrophoto_software/siril/frontend/AutoStretch.tsx", "")
    with pytest.raises(ValueError, match="Unexpected Registry content"):
        check_registry(archive, check_versions())

