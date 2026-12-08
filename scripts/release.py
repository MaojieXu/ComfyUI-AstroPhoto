"""Prepare and check the Extension Registry artifact; never publishes."""

import argparse
from contextlib import contextmanager
from pathlib import Path
import re
import os
import shutil
import subprocess
import tempfile
import zipfile

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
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
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        required = {"__init__.py",
                    "astrophoto/host/bootstrap.py", "astrophoto/api/routes.py", "astrophoto/system/status.py",
                     "astrophoto/core/config.py", "astrophoto/core/paths.py", "astrophoto/core/errors.py",
                    "astrophoto/database/manager.py", "astrophoto/database/models.py",
                    "astrophoto/api/contract.py", "astrophoto/assets/library/locations.py",
                    "astrophoto/assets/library/managed_delete.py", "astrophoto/assets/library/managed_rename.py",
                    "astrophoto/assets/groups/queries.py", "astrophoto/assets/groups/writes.py",
                    "astrophoto/storage/import_planner.py", "astrophoto/database/catalog_models.py",
                    "astrophoto/database/library_models.py", "astrophoto/database/equipment_models.py",
                    "astrophoto/equipment/snapshots.py",
                    "astrophoto/storage/runtime.py",
                    "astrophoto/assets/library/workspace_delete.py",
                    "astrophoto/assets/fits.py", "astrophoto/assets/library/fits_routes.py",
                    "astrophoto/workflow/preview/routes.py", "astrophoto/host/bundles.py",
                    "extension/__init__.py", "extension/siril/__init__.py",
                    "extension/core/__init__.py", "extension/core/bundle.py",
                    "extension/core/nodes/__init__.py", "extension/core/nodes/registry.py",
                    "extension/core/nodes/file_source.py", "extension/core/nodes/folder_source.py",
                    "extension/core/nodes/aggregate.py", "extension/core/nodes/extract_files.py",
                    "extension/core/nodes/collect_result.py",
                    "extension/node_components/__init__.py", "extension/node_components/definition.py",
                    "extension/node_components/ports.py", "extension/node_components/preview.py",
                    "extension/node_components/scientific.py",
                    "extension/siril/_dependencies.py", "extension/siril/bundle.py", "extension/siril/node.py",
                    "extension/siril/routes.py", "extension/siril/processing.py", "extension/siril/previews.py",
                    "extension/siril/resident_preview.py", "extension/siril/memory_preview.py", "extension/siril/preview_worker.py",
                    "extension/siril/software.py", "extension/siril/commands.py", "extension/siril/command_table.py",
                    "extension/siril/session.py", "extension/siril/command_presentation.py",
                    "extension/siril/cli.py", "extension/siril/schemas.py", "extension/siril/preview_routes.py",
                    "extension/siril/nodes/__init__.py",
                    "js/main.js", "js/assets/main.css", "locales/en/main.json", "locales/zh/main.json",
                    "locales/zh/nodeDefs.json",
                    "pyproject.toml", "requirements.txt", "LICENSE", "README.md",
                    "mcp/src/astrophoto_mcp/__init__.py", "mcp/src/astrophoto_mcp/server.py",
                    "mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md"}
        library_modules = ("assets/imports", "assets/direct_imports", "assets/library", "assets/catalog",
                           "assets/projects", "equipment/devices", "equipment/trains")
        required.update(f"astrophoto/{module}/routes.py" for module in library_modules)
        if not required.issubset(names):
            raise ValueError(f"Missing Registry files: {required - set(names)}")
        if {name for name in names if name.startswith("js/") and name.endswith(".js")} != {"js/main.js"}:
            raise ValueError("Registry must ship exactly one AstroPhoto JavaScript entry")
        allowed_roots = {"astrophoto", "extension", "js", "locales", "mcp"}
        allowed_files = {"__init__.py", "pyproject.toml", "requirements.txt", "LICENSE", "README.md"}
        for name in names:
            parts = Path(name).parts
            prohibited = {".pyc", ".db", ".sqlite", ".sqlite3", ".log", ".tmp"}
            private = {".astrophoto", "databases", "runtime", ".staging", "objects", "outputs", "backups"}
            suffix = Path(name).suffix
            if (".." in parts or "__pycache__" in parts or (private.intersection(parts) - ({"runtime"} if parts[0] == "mcp" else set()))
                    or suffix in prohibited or name.endswith(("-wal", "-shm", "-journal", ".lock"))
                    or (parts[0] == "astrophoto" and suffix != ".py")
                    or (parts[0] == "mcp" and not (name.startswith("mcp/src/astrophoto_mcp/") and
                        (suffix == ".py" or name.startswith("mcp/src/astrophoto_mcp/skills/"))))
                    or (parts[0] == "extension" and name != "extension/__init__.py"
                        and not (suffix == ".py" and (
                            parts[1:2] in {("core",), ("siril",)}
                            and (len(parts) == 3 or len(parts) == 4 and parts[2] == "nodes")
                            or parts[1:2] == ("node_components",) and len(parts) == 3)))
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
