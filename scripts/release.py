"""Prepare and check the Extension Registry artifact; never publishes."""

import argparse
from contextlib import contextmanager
from pathlib import Path
import re
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
STABLE_SEMVER = re.compile(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\Z")


@contextmanager
def chdir(path: Path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def metadata(root: Path = ROOT) -> dict:
    return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))


def check_versions(root: Path = ROOT, tag: str | None = None) -> str:
    project = metadata(root)["project"]
    version = project["version"]
    if not STABLE_SEMVER.fullmatch(version):
        raise ValueError("Use a stable SemVer X.Y.Z version")
    if tag is not None and tag != f"v{version}":
        raise ValueError(f"Tag {tag!r} does not match v{version}")
    return version


def sync_version(version: str | None = None, root: Path = ROOT) -> str:
    version = version or metadata(root)["project"]["version"]
    if not STABLE_SEMVER.fullmatch(version):
        raise ValueError("Use a stable SemVer X.Y.Z version")
    path = root / "pyproject.toml"
    text = path.read_text(encoding="utf-8")
    text, count = re.subn(r'^version = "[^"]+"$', f'version = "{version}"', text, count=1, flags=re.M)
    if count != 1:
        raise ValueError(f"Missing literal version in {path}")
    path.write_text(text, encoding="utf-8")
    return check_versions(root)


def registry_files(root: Path = ROOT) -> list[str]:
    """Include uncommitted new files for local review, filtered like Registry."""
    from pathspec import PathSpec

    spec = PathSpec.from_lines("gitwildmatch", (root / ".comfyignore").read_text(encoding="utf-8").splitlines())
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root
    ).decode("utf-8")
    files = {name for name in output.split("\0") if name and not spec.match_file(name) and (root / name).is_file()}
    if any((root / name).is_symlink() for name in files):
        raise ValueError("Registry input must not contain symbolic links")
    return sorted(files)


def check_registry(path: Path, version: str) -> list[str]:
    from astrophoto.nodes.registry import NODE_DEFINITIONS as CORE_DEFINITIONS

    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        required = {"__init__.py",
                    "src/astrophoto/host/bootstrap.py", "src/astrophoto/api/routes.py", "src/astrophoto/system/status.py",
                     "src/astrophoto/core/config.py", "src/astrophoto/core/paths.py", "src/astrophoto/core/errors.py",
                    "src/astrophoto/database/manager.py", "src/astrophoto/database/models.py",
                    "src/astrophoto/api/contract.py", "src/astrophoto/assets/library/locations.py",
                    "src/astrophoto/assets/library/managed_delete.py", "src/astrophoto/assets/library/managed_rename.py",
                    "src/astrophoto/assets/groups/queries.py", "src/astrophoto/assets/groups/writes.py",
                    "src/astrophoto/storage/import_planner.py", "src/astrophoto/database/catalog_models.py",
                    "src/astrophoto/database/library_models.py", "src/astrophoto/database/equipment_models.py",
                    "src/astrophoto/equipment/snapshots.py",
                    "src/astrophoto/storage/runtime.py",
                    "src/astrophoto/assets/library/workspace_delete.py",
                    "src/astrophoto/assets/fits.py", "src/astrophoto/assets/library/fits_routes.py",
                    "src/astrophoto/workflow/preview/routes.py", "src/astrophoto/host/bundles.py",
                    "src/astrophoto_software/siril/__init__.py",
                    "src/astrophoto/nodes/__init__.py", "src/astrophoto/nodes/bundle.py",
                    "src/astrophoto/nodes/_dependencies.py", "src/astrophoto/nodes/registry.py",
                    "src/astrophoto/host/scientific_node.py", "src/astrophoto/workflow/node_definition.py",
                    "src/astrophoto/workflow/preview/definition.py",
                    "src/astrophoto_software/siril/_dependencies.py", "src/astrophoto_software/siril/bundle.py", "src/astrophoto_software/siril/node.py",
                    "src/astrophoto_software/siril/routes.py", "src/astrophoto_software/siril/processing.py", "src/astrophoto_software/siril/previews.py",
                    "src/astrophoto_software/siril/resident_preview.py", "src/astrophoto_software/siril/memory_preview.py", "src/astrophoto_software/siril/preview_worker.py",
                    "src/astrophoto_software/siril/software.py", "src/astrophoto_software/siril/commands.py", "src/astrophoto_software/siril/command_table.py",
                    "src/astrophoto_software/siril/session.py", "src/astrophoto_software/siril/command_presentation.py",
                    "src/astrophoto_software/siril/cli.py", "src/astrophoto_software/siril/schemas.py", "src/astrophoto_software/siril/preview_routes.py",
                    "src/astrophoto_software/siril/nodes/__init__.py",
                    "js/main.js", "js/assets/main.css", "locales/en/main.json", "locales/zh/main.json",
                    "locales/zh/nodeDefs.json",
                    "pyproject.toml", "requirements.txt", "LICENSE", "README.md",
                    "src/astrophoto/mcp/__init__.py", "src/astrophoto/mcp/server.py",
                    "src/astrophoto/mcp/skills/astrophoto-management/SKILL.md"}
        library_modules = ("assets/imports", "assets/direct_imports", "assets/library", "assets/catalog",
                           "assets/projects", "equipment/devices", "equipment/trains")
        required.update(f"src/astrophoto/host/services/{module}.py" for module in
                        ("__init__", "canvas", "equipment", "imports", "library", "projects", "workflow"))
        required.add("src/astrophoto/host/mcp_runtime.py")
        required.update(f"src/astrophoto/{module}/routes.py" for module in library_modules)
        required.update("src/" + definition.backend.__module__.replace(".", "/") + ".py" for definition in CORE_DEFINITIONS)
        required.update(f"src/astrophoto/workflow/{module}.py" for module in (
            "__init__", "definition", "components", "registry", "comfy", "results",
            "execution/context", "execution/executor", "execution/batch", "execution/inputs",
        ))
        if not required.issubset(names):
            raise ValueError(f"Missing Registry files: {required - set(names)}")
        if {name for name in names if name.startswith("js/") and name.endswith(".js")} != {"js/main.js"}:
            raise ValueError("Registry must ship exactly one AstroPhoto JavaScript entry")
        allowed_roots = {"src", "js", "locales"}
        shipped_sources = {"astrophoto", "astrophoto_software"}
        allowed_files = {"__init__.py", "pyproject.toml", "requirements.txt", "LICENSE", "README.md"}
        for name in names:
            parts = Path(name).parts
            prohibited = {".pyc", ".db", ".sqlite", ".sqlite3", ".log", ".tmp"}
            private = {".astrophoto", "databases", "runtime", ".staging", "objects", "outputs", "backups"}
            suffix = Path(name).suffix
            mcp_source = parts[:3] == ("src", "astrophoto", "mcp")
            shipped = parts[0] == "src" and len(parts) > 2 and parts[1] in shipped_sources
            if (".." in parts or "__pycache__" in parts or (private.intersection(parts) - ({"runtime"} if mcp_source else set()))
                    or suffix in prohibited or name.endswith(("-wal", "-shm", "-journal", ".lock"))
                    or (parts[0] == "src" and not shipped)
                    or (shipped and "tests" in parts)
                    or parts[:3] == ("src", "astrophoto_software", "test")
                    or (shipped and suffix != ".py" and not (mcp_source and name.startswith("src/astrophoto/mcp/skills/")))
                    or (name not in allowed_files and parts[0] not in allowed_roots)):
                raise ValueError(f"Unexpected Registry content: {name}")
        project = tomllib.loads(archive.read("pyproject.toml").decode())["project"]
        if project["version"] != version or not any(dep.startswith("fastmcp==") for dep in project["dependencies"]):
            raise ValueError("Registry metadata version/dependency mismatch")
        if archive.read("requirements.txt").decode().splitlines() != project["dependencies"]:
            raise ValueError("Registry requirements must match project dependencies")
        return sorted(names)


def build_registry(output: Path, root: Path = ROOT) -> Path:
    """Stage runtime files, replace development-only metadata, use official packer."""
    import tomli_w
    from comfy_cli.file_utils import zip_files

    version = check_versions(root)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="astrophoto-registry-") as temp:
        stage = Path(temp)
        for name in registry_files(root):
            destination = stage / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, destination)
        config = metadata(root)
        runtime = {"project": config["project"], "tool": {"comfy": config["tool"]["comfy"]}}
        (stage / "pyproject.toml").write_text(tomli_w.dumps(runtime), encoding="utf-8")
        (stage / "requirements.txt").write_text("\n".join(runtime["project"]["dependencies"]) + "\n", encoding="utf-8")
        # A temporary index ensures the official packer sees new migration files,
        # without staging or modifying anything in the user's repository.
        subprocess.run(["git", "init", "-q"], cwd=stage, check=True)
        subprocess.run(["git", "add", "."], cwd=stage, check=True, capture_output=True)
        with chdir(stage):
            zip_files(str(output), includes=runtime["tool"]["comfy"]["includes"])
    check_registry(output, version)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sync = sub.add_parser("sync")
    sync.add_argument("version", nargs="?")
    check = sub.add_parser("check")
    check.add_argument("--tag")
    registry = sub.add_parser("registry")
    registry.add_argument("--output", type=Path, default=ROOT / "dist/registry.zip")
    artifacts = sub.add_parser("artifacts")
    artifacts.add_argument("--registry", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "sync":
        print(sync_version(args.version))
    elif args.command == "check":
        print(check_versions(tag=args.tag))
    elif args.command == "registry":
        print(build_registry(args.output))
    else:
        version = check_versions()
        names = check_registry(args.registry, version)
        print(f"Registry: {len(names)} files\n" + "\n".join(names))


if __name__ == "__main__":
    main()
