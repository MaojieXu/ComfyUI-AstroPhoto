from pathlib import Path
import zipfile
import subprocess
import sys
import re
import tomllib
from urllib.parse import urljoin

import pytest
from packaging.requirements import Requirement

from scripts.release import ROOT, build_registry, check_registry, check_versions, registry_files


def test_local_observation_data_is_excluded_from_registry_and_git():
    from pathspec import PathSpec

    for ignore in (".comfyignore", ".gitignore"):
        spec = PathSpec.from_lines("gitwildmatch", (ROOT / ignore).read_text(encoding="utf-8").splitlines())
        assert spec.match_file("测试数据/observation/frame.fit")
    assert not any(name.startswith("测试数据/") for name in registry_files())


@pytest.mark.parametrize("leak", ["mcp/src/leaked.py", "mcp/tests/leaked.py", "astrophoto/databases/assets.db", "astrophoto/.astrophoto/config/settings.json"])
def test_registry_archive(tmp_path, leak):
    files = registry_files()
    assert not any(Path(name).parts[0] in {"reference", "frontend", "tests", "benchmark"} for name in files)
    archive = build_registry(tmp_path / "registry.zip")
    names = check_registry(archive, check_versions())
    assert "mcp/src/astrophoto_mcp/server.py" in names
    assert "mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md" in names
    assert "locales/zh/main.json" in names
    with zipfile.ZipFile(archive, "a") as package:
        package.writestr(leak, "")
    with pytest.raises(ValueError, match="Unexpected Registry"):
        check_registry(archive, check_versions())


def test_registry_loads_library_http_and_declares_its_validator(tmp_path):
    archive = build_registry(tmp_path / "registry.zip")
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
sys.path.insert(0, str(installed / "mcp" / "src"))
original_version = importlib.metadata.version
def reject_old_distribution(name):
    if name == "astrophoto-mcp":
        raise importlib.metadata.PackageNotFoundError(name)
    return original_version(name)
importlib.metadata.version = reject_old_distribution
import astrophoto_mcp.server
assert astrophoto_mcp.__version__ == __import__("tomllib").loads((installed / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
assert Path(astrophoto_mcp.server.__file__).is_relative_to(installed)

# Construct the shipped HTTP app without independent package metadata.
from astrophoto_mcp.runtime.connections import ConnectionRegistry
assert astrophoto_mcp.server.create_http_app("http://127.0.0.1:8188", "test-host", ConnectionRegistry(), route_prefix="/astrophoto-instance/test-host/")
from astrophoto.api import routes
from astrophoto.storage import runtime

assert Path(routes.__file__).is_relative_to(installed)
assert Path(runtime.__file__).is_relative_to(installed)
table = RouteTableDef()
routes.register_routes(table, SimpleNamespace(processing_bundle=None, mcp=None))
registered = {(item.method, item.path) for item in table}
assert ('POST', '/astrophoto/v1/library/direct-imports') in registered
assert ('PATCH', '/astrophoto/v1/equipment/{id}') in registered
"""
    subprocess.run([sys.executable, "-I", "-c", smoke, str(installed)], cwd=tmp_path, check=True)


def test_built_frontend_external_urls_preserve_proxy_prefix():
    source = (ROOT / "js/main.js").read_text(encoding="utf-8")
    imports = re.findall(r'\bimport\s*\{[^}]+\}\s*from\s*"([^"]+)"', source)
    assert set(imports) == {"../../scripts/app.js"}
    for url in imports:
        assert urljoin("http://comfy.test/proxy/extensions/ComfyUI_AstroPhoto/main.js", url).startswith("http://comfy.test/proxy/scripts/")


# Pi review supplement: CASE-01 01-B and CASE-08 08-A. The migration added an
# `extension/` package to the Registry and moved Siril into it, so the release
# filter and the public/bundle direction need a regression check.


def test_registry_archive_ships_core_siril_and_node_components_runtime(tmp_path):
    from extension.siril.registry import NODE_DEFINITIONS

    files = registry_files()
    assert "extension/__init__.py" in files
    shipped = {name for name in files if name.startswith("extension/")}
    expected = {
        "extension/__init__.py",
        "extension/node_components/__init__.py",
        "extension/node_components/definition.py",
        "extension/node_components/ports.py",
        "extension/node_components/preview.py",
        "extension/node_components/scientific.py",
        "extension/core/__init__.py",
        "extension/core/bundle.py",
        "extension/core/nodes/__init__.py",
        "extension/core/nodes/registry.py",
        "extension/core/nodes/file_source.py",
        "extension/core/nodes/folder_source.py",
        "extension/core/nodes/aggregate.py",
        "extension/core/nodes/extract_files.py",
        "extension/core/nodes/collect_result.py",
        "extension/siril/__init__.py",
        "extension/siril/_dependencies.py",
        "extension/siril/bundle.py",
        "extension/siril/command_table.py",
        "extension/siril/command_presentation.py",
        "extension/siril/commands.py",
        "extension/siril/node.py",
        "extension/siril/node_definition.py",
        "extension/siril/registry.py",
        "extension/siril/previews.py",
        "extension/siril/processing.py",
        "extension/siril/routes.py",
        "extension/siril/software.py",
        "extension/siril/cli.py",
        "extension/siril/schemas.py",
        "extension/siril/preview_routes.py",
        "extension/siril/nodes/__init__.py",
    }
    expected.update(definition.load.__module__.replace(".", "/") + ".py" for definition in NODE_DEFINITIONS)
    assert expected <= shipped
    for filename in shipped - {name for name in expected if not name.startswith("extension/siril/")}:
        assert filename.startswith("extension/siril/"), filename
        module = filename.removeprefix("extension/siril/")
        assert ("/" not in module or module.startswith("nodes/") and module.count("/") == 1) and module.endswith(".py") and not module.rsplit("/", 1)[-1].startswith("test_"), filename
    assert not [name for name in files if name.startswith("extension/siril/frontend")]
    assert not [name for name in files if name.startswith("extension/node_components/frontend")]

    archive = build_registry(tmp_path / "registry.zip")
    names = set(check_registry(archive, check_versions()))
    assert expected <= names
    assert not any(name.startswith("nodes/") for name in names)
    with zipfile.ZipFile(archive, "a") as package:
        package.writestr("extension/siril/frontend/AutoStretch.tsx", "")
    with pytest.raises(ValueError, match="Unexpected Registry content"):
        check_registry(archive, check_versions())


def test_public_sources_stay_independent_of_the_processing_bundle():
    def sources(*roots, suffixes):
        for root in roots:
            for path in (ROOT / root).rglob("*"):
                if path.is_file() and path.suffix in suffixes and "__pycache__" not in path.parts:
                    yield path, path.read_text(encoding="utf-8")

    # The public frontend must not own Siril entries, components or requests.
    frontend = list(sources("frontend/src", suffixes={".ts", ".tsx", ".vue", ".json"}))
    assert len(frontend) > 30
    for path, text in frontend:
        assert "siril" not in text.lower(), f"Siril-specific public frontend source: {path}"
        public = text.replace("extension/node_components/", "")
        assert "extension/" not in public and "from 'extension" not in public, f"public frontend imports a bundle: {path}"

    # The public backend keeps the bundle protocol, never a concrete bundle.
    forbidden = (
        "SirilBundle",
        "siril_routes",
        "extension.siril",
        "extension/siril",
        "SoftwareService",
        "PreviewService",
        "formal_run",
        "renderCandidate",
    )
    backend = list(sources("astrophoto", "extension/core", "extension/node_components", suffixes={".py"}))
    assert len(backend) > 30
    for path, text in backend:
        for token in forbidden:
            assert token not in text, f"public backend references {token}: {path}"
