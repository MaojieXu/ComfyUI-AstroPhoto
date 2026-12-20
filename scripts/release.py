"""Prepare and check the Extension Registry artifact; never publishes."""

import argparse
from contextlib import contextmanager
from pathlib import Path
import re
import os
import shutil
import subprocess
import stat
import sys
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = {
    "__init__.py", "pyproject.toml", "requirements.txt", "LICENSE", "README.md",
    "js/main.js", "js/assets/main.css", "locales/en/main.json", "locales/zh/main.json",
    "locales/zh/nodeDefs.json", "src/astrophoto/__init__.py", "src/astrophoto/host/extension.py",
    "src/astrophoto/mcp/operations/projects.py", "src/astrophoto/mcp/operations/assets.py", "src/astrophoto/mcp/operations/equipment.py",
    "src/astrophoto/mcp/skills/astrophoto-management/SKILL.md",
    "src/astrophoto/mcp/skills/assets/SKILL.md", "src/astrophoto/mcp/skills/projects/SKILL.md",
}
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
    """Verify the release version and the dependency list read by ComfyUI Manager."""
    project = metadata(root)["project"]
    version = project["version"]
    if not STABLE_SEMVER.fullmatch(version):
        raise ValueError("Use a stable SemVer X.Y.Z version")
    if tag is not None and tag != f"v{version}":
        raise ValueError(f"Tag {tag!r} does not match v{version}")
    requirements = (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
    if requirements != project["dependencies"]:
        raise ValueError(
            "ComfyUI Manager requirements.txt differs from pyproject.toml project.dependencies. "
            "Run python scripts/release.py sync to regenerate requirements.txt."
        )
    return version


def sync_version(version: str | None = None, root: Path = ROOT) -> str:
    """Sync the release version and Manager's root requirements from project metadata."""
    project = metadata(root)["project"]
    version = version or project["version"]
    if not STABLE_SEMVER.fullmatch(version):
        raise ValueError("Use a stable SemVer X.Y.Z version")
    if version != project["version"]:
        path = root / "pyproject.toml"
        text = path.read_text(encoding="utf-8")
        text, count = re.subn(r'^version = "[^"]+"$', f'version = "{version}"', text, count=1, flags=re.M)
        if count != 1:
            raise ValueError(f"Missing literal version in {path}")
        path.write_text(text, encoding="utf-8")
    (root / "requirements.txt").write_text("\n".join(project["dependencies"]) + "\n", encoding="utf-8")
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


def allowed_file(name: str) -> bool:
    """Check delivery boundaries independently of the repository's ignore rules."""
    parts = name.split("/")
    if any(part in {"", ".", ".."} or "\\" in part or ":" in part for part in parts):
        return False
    if name in REQUIRED_FILES:
        return True
    private = {"tests", "__pycache__", ".astrophoto", ".artifact", "databases", ".staging", "objects", "outputs", "backups"}
    prohibited = (".lock", ".db", ".sqlite", ".sqlite3", ".log", ".tmp", ".pyc", "-wal", "-shm", "-journal")
    if private.intersection(parts) or name.endswith(prohibited):
        return False
    if parts[0] == "locales":
        return name.endswith(".json")
    return name.startswith("src/astrophoto/") and name.endswith(".py")


def check_registry(path: Path, version: str, root: Path = ROOT) -> list[str]:
    """Compare a built archive with its source checkout and the delivery contract."""
    expected = set(registry_files(root))
    with zipfile.ZipFile(path) as archive:
        names = set()
        for entry in archive.infolist():
            name = entry.filename
            if name in names or stat.S_ISLNK(entry.external_attr >> 16) or not allowed_file(name):
                raise ValueError(f"Unexpected Registry content: {name}")
            names.add(name)

        missing = (expected | REQUIRED_FILES) - names
        extra = names - expected
        if missing or extra:
            raise ValueError(f"Missing Registry files: {sorted(missing)}; Unexpected Registry files: {sorted(extra)}")
        if not any(name.startswith("src/astrophoto/") and name.endswith(".py") for name in names):
            raise ValueError("Missing Registry runtime source: src/astrophoto/")

        for name in names - {"pyproject.toml"}:
            content = archive.read(name)
            if content != (root / name).read_bytes() or (name in REQUIRED_FILES and not content.strip()):
                raise ValueError(f"Empty or modified Registry file: {name}")
        config = metadata(root)
        source = config["project"]
        runtime = tomllib.loads(archive.read("pyproject.toml").decode())
        if runtime != {"project": source, "tool": {"comfy": config["tool"]["comfy"]}} or source["version"] != version:
            raise ValueError("Registry pyproject.toml [project] differs from source metadata")
        if archive.read("requirements.txt").decode().splitlines() != source["dependencies"]:
            raise ValueError("Registry requirements.txt must match source dependencies")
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
        # A temporary index ensures the official packer sees all selected files,
        # without staging or modifying anything in the user's repository.
        subprocess.run(["git", "init", "-q"], cwd=stage, check=True)
        subprocess.run(["git", "add", "."], cwd=stage, check=True, capture_output=True)
        with chdir(stage):
            zip_files(str(output), includes=runtime["tool"]["comfy"]["includes"])
    check_registry(output, version, root)
    return output


def verify_install(path: Path) -> None:
    """Load only the extracted extension, then compare the official CLI's staged payload."""
    from comfy_cli.file_utils import zip_files

    with tempfile.TemporaryDirectory(prefix="astrophoto-install-") as temp:
        stage = Path(temp) / "extension"
        with zipfile.ZipFile(path) as archive:
            archive.extractall(stage)
        subprocess.run([sys.executable, "-I", "-B", str(ROOT / "tests/support/registry_entry.py")], cwd=stage, check=True)
        subprocess.run(["git", "init", "-q"], cwd=stage, check=True)
        subprocess.run(["git", "-c", "core.autocrlf=false", "add", "--", *sorted({p.parts[0] for p in map(Path, registry_files())})], cwd=stage, check=True)
        repacked = Path(temp) / "publish.zip"
        with chdir(stage):
            zip_files(str(repacked), includes=metadata(stage)["tool"]["comfy"]["includes"])
        check_registry(repacked, check_versions())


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
    artifacts.add_argument("--verify-install", action="store_true")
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
        if args.verify_install:
            verify_install(args.registry)
        print(f"Registry: {len(names)} files\n" + "\n".join(names))


if __name__ == "__main__":
    main()
