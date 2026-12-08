"""Declared Data Root directories and the one place that prepares them.

Declarations are plain data: importing this module and building a layout never
touch the filesystem. ``DataRootLayout.prepare`` creates only the directories
declared for one phase, so the fixed layout is visible without reading the
initialization code. Dynamic workflow, node and workspace paths stay with their
owners and are not listed here.
"""

import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from ..core.errors import StorageError
from .paths import checked_path

CreateAt = Literal["open", "component_enable", "storage_recovery"]
Lifetime = Literal["persistent", "runtime"]


@dataclass(frozen=True, slots=True)
class DirectorySpec:
    """One fixed directory inside the Data Root and the component owning it."""

    owner: str
    relative_path: PurePosixPath
    create_at: CreateAt
    lifetime: Lifetime

    def __post_init__(self):
        if (not isinstance(self.owner, str) or not self.owner.isidentifier()
                or self.create_at not in ("open", "component_enable", "storage_recovery")
                or self.lifetime not in ("persistent", "runtime")):
            raise StorageError("INVALID_STORAGE_PATH", "Invalid Data Root directory declaration")
        path = PurePosixPath(self.relative_path) if not isinstance(self.relative_path, PurePosixPath) else self.relative_path
        if (path.is_absolute() or ".." in path.parts or not path.parts
                or any(part in {"", "."} for part in path.parts)):
            raise StorageError("INVALID_STORAGE_PATH", "Data Root directory escapes the root")
        object.__setattr__(self, "relative_path", path)


@dataclass(frozen=True, slots=True)
class ComponentSpec:
    """A Data Root component and the fixed directories it declares."""

    name: str
    directories: tuple[DirectorySpec, ...] = ()

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.isidentifier():
            raise StorageError("INVALID_STORAGE_PATH", "Invalid Data Root component name")
        if any(directory.owner != self.name for directory in self.directories):
            raise StorageError("INVALID_STORAGE_PATH", f"Directory owner does not match component {self.name}")


@dataclass(frozen=True, slots=True)
class DataRootLayout:
    """The complete fixed layout; conflicts are rejected when it is declared."""

    components: tuple[ComponentSpec, ...]

    def __post_init__(self):
        names = set()
        owners = {}
        for component in self.components:
            if component.name in names:
                raise StorageError("INVALID_STORAGE_PATH", f"Duplicate Data Root component {component.name}")
            names.add(component.name)
            for directory in component.directories:
                if previous := owners.get(directory.relative_path):
                    raise StorageError("STORAGE_PATH_CONFLICT",
                                       f"{directory.relative_path} is declared by {previous} and {component.name}")
                owners[directory.relative_path] = component.name

    def directories(self, create_at: CreateAt) -> tuple[DirectorySpec, ...]:
        return tuple(directory for component in self.components for directory in component.directories
                     if directory.create_at == create_at)

    def prepare(self, root: Path, create_at: CreateAt = "open", *,
                preserve_missing: frozenset[PurePosixPath] = frozenset()) -> tuple[Path, ...]:
        """Create the declared directories for one phase and return them."""
        declared = [(directory, root / directory.relative_path) for directory in self.directories(create_at)]
        # Validate every declared path before creating any of them.
        missing = [path for directory, path in declared
                   if not _directory_exists(path) and directory.relative_path not in preserve_missing]
        for path in missing:
            _create_directory(path)
        # A directory checked earlier can disappear while the later ones are created.
        for directory, path in declared:
            if directory.relative_path not in preserve_missing and not _directory_exists(path):
                raise StorageError("STORAGE_INITIALIZATION_FAILED",
                                   "Storage directory disappeared after preparation",
                                   details={"path": str(path)})
        return tuple(path for _, path in declared)


def _create_directory(path: Path) -> None:
    try:
        path.mkdir()
    except FileExistsError as exc:
        if not _directory_exists(path):
            raise StorageError("STORAGE_INITIALIZATION_FAILED",
                               "Storage directory disappeared after concurrent creation",
                               details={"path": str(path)}) from exc


def _directory_exists(path: Path) -> bool:
    try:
        info = checked_path(path).lstat()
    except FileNotFoundError:
        return False
    except StorageError as exc:
        raise StorageError(exc.code, str(exc), details={"path": str(path)}) from exc
    if not stat.S_ISDIR(info.st_mode):
        raise StorageError("INVALID_STORAGE_PATH", "Expected a storage directory", details={"path": str(path)})
    return True


DEFAULT_LAYOUT = DataRootLayout((
    ComponentSpec("configuration", (
        DirectorySpec("configuration", PurePosixPath("config"), "open", "persistent"),
    )),
    ComponentSpec("database", (
        DirectorySpec("database", PurePosixPath("database"), "open", "persistent"),
    )),
    ComponentSpec("storage", (
        DirectorySpec("storage", PurePosixPath("storage"), "open", "persistent"),
        DirectorySpec("storage", PurePosixPath("storage-recovery"), "storage_recovery", "persistent"),
    )),
    ComponentSpec("extensions", (
        DirectorySpec("extensions", PurePosixPath("extensions"), "component_enable", "persistent"),
    )),
    ComponentSpec("runtime", (
        DirectorySpec("runtime", PurePosixPath("runtime"), "open", "runtime"),
        DirectorySpec("runtime", PurePosixPath("runtime/locks"), "open", "runtime"),
        DirectorySpec("runtime", PurePosixPath("runtime/logs"), "open", "runtime"),
        # The cache owner claims this directory with its identity marker on first use.
        DirectorySpec("runtime", PurePosixPath("runtime/cache"), "component_enable", "runtime"),
    )),
))
