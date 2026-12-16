import shutil
import zipfile
import subprocess
import sys
import re
import tomllib
from urllib.parse import urljoin

import pytest
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet

from scripts.release import ROOT, build_registry, check_registry, check_versions, registry_files


@pytest.fixture(scope="module")
def source_root(tmp_path_factory):
    """Build a standalone public extension with no concrete Software installed."""
    root = tmp_path_factory.mktemp("source")
    for name in (".comfyignore", "pyproject.toml", "requirements.txt", "LICENSE", "README.md"):
        shutil.copyfile(ROOT / name, root / name)
    for name in ("locales", "src/astrophoto"):
        shutil.copytree(ROOT / name, root / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (root / "__init__.py").write_text('WEB_DIRECTORY = "./js"\n', encoding="utf-8")
    (root / "js/assets").mkdir(parents=True)
    (root / "js/main.js").touch()
    (root / "js/assets/main.css").touch()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    return root


@pytest.fixture(scope="module")
def shared_registry(tmp_path_factory, source_root):
    return build_registry(tmp_path_factory.mktemp("registry") / "registry.zip", source_root)


def test_local_observation_data_is_excluded_from_registry_and_git():
    from pathspec import PathSpec

    for ignore in (".comfyignore", ".gitignore"):
        spec = PathSpec.from_lines("gitwildmatch", (ROOT / ignore).read_text(encoding="utf-8").splitlines())
        assert spec.match_file("测试数据/observation/frame.fit")


@pytest.mark.parametrize("leak", ["tests/leak.py", "src/astrophoto/databases/assets.db", "src/frontend/leak.py",
                                  "src/astrophoto/tests/leak.py", "js/extra.js", ".artifact/data.json"])
def test_filter_cannot_authorize_private_files(tmp_path, source_root, leak):
    root = tmp_path / "source"
    shutil.copytree(source_root, root)
    (root / ".comfyignore").write_text(".comfyignore\n", encoding="utf-8")
    (root / leak).parent.mkdir(parents=True, exist_ok=True)
    (root / leak).touch()
    with pytest.raises(ValueError, match=re.escape(leak)):
        build_registry(tmp_path / "registry.zip", root)


def test_registry_tracks_runtime_moves_and_omissions(tmp_path, source_root):
    root = tmp_path / "source"
    shutil.copytree(source_root, root)
    module = root / "src/astrophoto/sample.py"
    module.touch()
    archive = build_registry(tmp_path / "registry.zip", root)
    moved = module.rename(module.with_name("renamed.py"))
    with pytest.raises(ValueError, match="renamed.py.*sample.py"):
        check_registry(archive, check_versions(root), root)
    build_registry(archive, root)
    assert moved.relative_to(root).as_posix() in registry_files(root)


def test_required_resource_cannot_be_filtered(tmp_path, source_root):
    root = tmp_path / "source"
    shutil.copytree(source_root, root)
    with (root / ".comfyignore").open("a", encoding="utf-8") as rules:
        rules.write("\nlocales/zh/nodeDefs.json\n")
    with pytest.raises(ValueError, match="locales/zh/nodeDefs.json"):
        build_registry(tmp_path / "registry.zip", root)


def test_matching_archive_dependencies_must_agree_with_source(tmp_path, shared_registry, source_root):
    import tomli_w

    archive = tmp_path / "changed.zip"
    with zipfile.ZipFile(shared_registry) as source, zipfile.ZipFile(archive, "w") as output:
        for name in source.namelist():
            data = source.read(name)
            if name == "pyproject.toml":
                config = tomllib.loads(data.decode())
                config["project"]["dependencies"] = ["example"]
                data = tomli_w.dumps(config).encode()
            elif name == "requirements.txt":
                data = b"example\n"
            output.writestr(name, data)
    with pytest.raises(ValueError, match="pyproject.toml"):
        check_registry(archive, check_versions(source_root), source_root)


def test_registry_loads_library_http_and_declares_its_validator(tmp_path, shared_registry):
    archive = shared_registry
    installed = tmp_path / "installed"
    with zipfile.ZipFile(archive) as package:
        package.extractall(installed)
    project = tomllib.loads((installed / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    supported = SpecifierSet(project["requires-python"])
    assert [minor for minor in range(11, 16) if f"3.{minor}" in supported] == [12, 13, 14]
    assert ".".join(map(str, sys.version_info[:3])) in supported
    validator, = [dep for dep in project["dependencies"] if Requirement(dep).name == "pydantic"]
    assert validator in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert (installed / "requirements.txt").read_text(encoding="utf-8").splitlines() == project["dependencies"]
    assert {"fastmcp", "httpx", "mcp-types", "psutil", "uvicorn"} <= {Requirement(dep).name for dep in project["dependencies"]}

    # Isolate sys.path so imports only succeed if the built Registry ships the modules.
    smoke = """
import sys
from pathlib import Path
from types import SimpleNamespace

from aiohttp.web import RouteTableDef

installed = Path(sys.argv[1])
sys.path.insert(0, str(installed))
sys.path.insert(0, str(installed / "src"))
import astrophoto.mcp.server
assert astrophoto.mcp.__version__ == __import__("tomllib").loads((installed / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
assert Path(astrophoto.mcp.server.__file__).is_relative_to(installed)

# Construct the shipped HTTP app without independent package metadata.
from astrophoto.mcp.runtime.connections import ConnectionRegistry
assert astrophoto.mcp.server.create_http_app("http://127.0.0.1:8188", ConnectionRegistry())
import asyncio
from fastmcp import Client

async def discover():
    async with Client(astrophoto.mcp.server.create_server("http://127.0.0.1:1")) as client:
        assert {item.name for item in await client.list_tools()} == {
            "usage_guide", "list_tool_categories", "list_category_tools", "call_tool"}
        categories = (await client.call_tool("list_tool_categories", {})).data["categories"]
        names = set()
        for category in categories:
            page = await client.call_tool("list_category_tools", {"category": category["name"]})
            names.update(item["name"] for item in page.data["tools"])
        assert {"node_preview", "node_decide", "node_compare"} <= names
        assert {"equipment_update", "equipment_group_update"} <= names

asyncio.run(discover())
from astrophoto.api import routes

assert Path(routes.__file__).is_relative_to(installed)
table = RouteTableDef()
routes.register_routes(table, SimpleNamespace(mcp=None))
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

