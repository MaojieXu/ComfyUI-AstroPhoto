"""Prepare and check the Extension Registry artifact; never publishes."""

import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = {
    "__init__.py",
    "pyproject.toml",
    "requirements.txt",
    "LICENSE",
    "README.md",
    "js/main.js",
    "js/assets/main.css",
    "locales/en/main.json",
    "locales/zh/main.json",
    "locales/zh/nodeDefs.json",
    "src/astrophoto/__init__.py",
    "src/astrophoto/core/i18n/__init__.py",
    "src/astrophoto/core/i18n/en/dialogs.json",
    "src/astrophoto/core/i18n/en/errors.json",
    "src/astrophoto/core/i18n/zh-CN/dialogs.json",
    "src/astrophoto/core/i18n/zh-CN/errors.json",
    "src/astrophoto/host/extension.py",
    "src/astrophoto/mcp/operations/assets.py",
    "src/astrophoto/mcp/operations/equipment.py",
    "src/astrophoto/mcp/skills/astrophoto-management/SKILL.md",
    "src/astrophoto/mcp/skills/assets/SKILL.md",
    "src/astrophoto/mcp/skills/node-tuning/SKILL.md",
    "src/astrophoto_software/basic_nodes/__init__.py",
    "src/astrophoto_software/basic_nodes/bundle.py",
    "src/astrophoto_software/basic_nodes/registry.py",
    "src/astrophoto_software/core_nodes/bundle.py",
    "src/astrophoto_software/core_nodes/registry.py",
    "src/astrophoto_software/windows_version.py",
    "src/astrophoto_software/rc_astro/bundle.py",
    "src/astrophoto_software/rc_astro/registry.py",
    "src/astrophoto_software/rc_astro/adapter/driver.py",
    "src/astrophoto_software/rc_astro/adapter/events.py",
    "src/astrophoto_software/rc_astro/adapter/discovery.py",
    "src/astrophoto_software/rc_astro/adapter/image_exchange.py",
    "src/astrophoto_software/rc_astro/i18n/en/bundle.json",
    "src/astrophoto_software/rc_astro/i18n/zh-CN/bundle.json",
    "src/astrophoto_software/pixinsight/__init__.py",
    "src/astrophoto_software/pixinsight/bundle.py",
    "src/astrophoto_software/pixinsight/registry.py",
    "src/astrophoto_software/pixinsight/adapter/__init__.py",
    "src/astrophoto_software/pixinsight/adapter/driver.py",
    "src/astrophoto_software/pixinsight/adapter/session.py",
    "src/astrophoto_software/pixinsight/adapter/image_exchange.py",
    "src/astrophoto_software/pixinsight/adapter/scripts/request_worker.js",
    "src/astrophoto_software/pixinsight/adapter/scripts/image_exchange.jsh",
    "src/astrophoto_software/pixinsight/adapter/scripts/native_processes.jsh",
    "src/astrophoto_software/pixinsight/nodes/color/lrgb_combination.py",
    "src/astrophoto_software/pixinsight/i18n/en/bundle.json",
    "src/astrophoto_software/pixinsight/i18n/zh-CN/bundle.json",
    "src/astrophoto_software/siril/__init__.py",
    "src/astrophoto_software/siril/bundle.py",
    "src/astrophoto_software/siril/registry.py",
    "src/astrophoto_software/siril/adapter/__init__.py",
    "src/astrophoto_software/siril/adapter/arguments.py",
    "src/astrophoto_software/siril/adapter/driver.py",
    "src/astrophoto_software/siril/adapter/image_bridge.py",
    "src/astrophoto_software/siril/adapter/session.py",
    "src/astrophoto_software/siril/adapter/workspace.py",
}
EXCLUDED_SOFTWARE_FILES = {
    "src/astrophoto_software/image_demo.py",
    "src/astrophoto_software/siril/i18n/en/stretch/auto_stretch.json",
    "src/astrophoto_software/siril/i18n/zh-CN/stretch/auto_stretch.json",
}
PRIVATE_PARTS = {
    "tests",
    "docs",
    "probes",
    "__pycache__",
    ".astrophoto",
    ".artifact",
    "databases",
    ".staging",
    "objects",
    "outputs",
    "backups",
}
PROHIBITED_SUFFIXES = (
    ".lock",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".log",
    ".tmp",
    ".pyc",
    "-wal",
    "-shm",
    "-journal",
)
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


def _repository_files(root: Path) -> set[str]:
    """Enumerate repository paths used to validate release coverage."""
    output = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root).decode("utf-8")
    return {name for name in output.split("\0") if name and (root / name).is_file()}


def registry_files(root: Path = ROOT) -> list[str]:
    """Include uncommitted new files for local review, filtered like Registry."""
    from pathspec import PathSpec

    spec = PathSpec.from_lines("gitwildmatch", (root / ".comfyignore").read_text(encoding="utf-8").splitlines())
    files = {name for name in _repository_files(root) if not spec.match_file(name)}
    links = sorted(name for name in files if (root / name).is_symlink())
    if links:
        raise ValueError(f"PACK002 Unexpected Registry content: symbolic link {links[0]}")
    return sorted(files)


def allowed_file(name: str) -> bool:
    """Check delivery boundaries independently of the repository's ignore rules."""
    parts = name.split("/")
    if any(part in {"", ".", ".."} or "\\" in part or ":" in part or "\x00" in part for part in parts):
        return False
    if name in REQUIRED_FILES:
        return True
    if name in EXCLUDED_SOFTWARE_FILES or PRIVATE_PARTS.intersection(parts) or name.endswith(PROHIBITED_SUFFIXES):
        return False
    if parts[0] == "locales":
        return name.endswith(".json")
    if name.startswith("src/astrophoto/"):
        return name.endswith(".py") or (name.startswith("src/astrophoto/core/i18n/") and name.endswith(".json"))
    if name.startswith("src/astrophoto_software/"):
        return name.endswith(".py") or ("i18n" in parts[1:-1] and name.endswith(".json"))
    return False


def contract_files(root: Path = ROOT) -> list[str]:
    """List runtime delivery files independently of .comfyignore."""
    files = {name for name in REQUIRED_FILES if (root / name).is_file() and not (root / name).is_symlink() and allowed_file(name)}
    for relative in ("src/astrophoto", "src/astrophoto_software", "locales"):
        base = root / relative
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            name = path.relative_to(root).as_posix()
            if allowed_file(name):
                files.add(name)
    return sorted(files)


def check_registry(path: Path, version: str, root: Path = ROOT) -> list[str]:
    """Compare a built archive with its source checkout and the delivery contract."""
    expected = set(contract_files(root)) | set(REQUIRED_FILES)
    with zipfile.ZipFile(path) as archive:
        names = set()
        for entry in archive.infolist():
            name = entry.filename
            if entry.is_dir() or name in names or stat.S_ISLNK(entry.external_attr >> 16) or not allowed_file(name):
                raise ValueError(f"PACK002 Unexpected Registry content: {name}")
            names.add(name)

        missing = expected - names
        if missing:
            raise ValueError(f"PACK001 Missing Registry files: {', '.join(sorted(missing))}")
        extra = names - expected
        if extra:
            raise ValueError(f"PACK002 Unexpected Registry files: {', '.join(sorted(extra))}")
        if not any(name.startswith("src/astrophoto/") and name.endswith(".py") for name in names):
            raise ValueError("PACK001 Missing Registry runtime source: src/astrophoto/")
        missing_source = sorted(name for name in names if not (root / name).is_file() or (root / name).is_symlink())
        if missing_source:
            raise ValueError(f"PACK002 Unexpected Registry files: {', '.join(missing_source)}")

        config = metadata(root)
        source = config["project"]
        runtime = tomllib.loads(archive.read("pyproject.toml").decode("utf-8"))
        if runtime != {"project": source, "tool": {"comfy": config["tool"]["comfy"]}} or source["version"] != version:
            raise ValueError("Registry pyproject.toml [project] differs from source metadata")
        if archive.read("requirements.txt").decode("utf-8").splitlines() != source["dependencies"]:
            raise ValueError("Registry requirements.txt must match source dependencies")
        for name in sorted(names - {"pyproject.toml"}):
            content = archive.read(name)
            if content != (root / name).read_bytes() or (name in REQUIRED_FILES and not content.strip()):
                raise ValueError(f"Empty or modified Registry file: {name}")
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


def verify_install(path: Path, names: list[str] | None = None) -> None:
    """Load only the extracted extension, then compare the official CLI's staged payload."""
    from comfy_cli.file_utils import zip_files

    version = check_versions()
    if names is None:
        names = check_registry(path, version)
    with tempfile.TemporaryDirectory(prefix="astrophoto-install-") as temp:
        stage = Path(temp) / "extension"
        with zipfile.ZipFile(path) as archive:
            archive.extractall(stage)
        subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts/registry_entry.py")], cwd=stage, check=True)
        subprocess.run(["git", "init", "-q"], cwd=stage, check=True)
        entries = sorted({name.split("/", 1)[0] for name in names})
        subprocess.run(
            ["git", "-c", "core.autocrlf=false", "add", "--", *entries],
            cwd=stage,
            check=True,
        )
        repacked = Path(temp) / "publish.zip"
        with chdir(stage):
            zip_files(str(repacked), includes=metadata(stage)["tool"]["comfy"]["includes"])
        check_registry(repacked, version)


def main() -> None:
    """Run the requested release operation and report its outcome."""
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
            verify_install(args.registry, names)
        print(f"Registry: {len(names)} files\n" + "\n".join(names))


if __name__ == "__main__":
    main()
