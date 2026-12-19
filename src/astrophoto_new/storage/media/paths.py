"""Validate managed keys, resolve paths and allocate names under a single storage root."""

from __future__ import annotations

import uuid
from pathlib import Path

from ...core.paths import checked_path, safe_join, validate_filename, validate_path
from ...domain.assets import AssetMediaType
from ..layout import StorageLayout

_MEDIA_DIRECTORIES: dict[AssetMediaType, str] = {
    "image": "images",
    "sequence": "sequences",
    "video": "videos",
}
_MAX_ASSET_ID = 9_007_199_254_740_991


def check_directory(path: Path) -> None:
    checked_path(path)
    if not path.is_dir():
        raise NotADirectoryError(path)


def key_parts(relative_key: str) -> tuple[str, ...]:
    if not isinstance(relative_key, str) or "\\" in relative_key or ":" in relative_key:
        raise ValueError("Expected a root-relative key")
    parts = tuple(relative_key.split("/"))
    if any(not part or part in (".", "..") for part in parts):
        raise ValueError("Invalid root-relative key")
    for part in parts:
        validate_filename(part)
    return parts


def within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def validate_operation_id(operation_id: int) -> None:
    if isinstance(operation_id, bool) or not isinstance(operation_id, int) or not 1 <= operation_id <= _MAX_ASSET_ID:
        raise ValueError("Invalid operation ID")


def validate_index(index: int) -> None:
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise ValueError("Invalid operation item index")


class ManagedMediaFiles:
    """Resolve managed asset and staging paths within one verified storage layout."""

    def __init__(self, layout: StorageLayout) -> None:
        self.layout = layout
        self.root = checked_path(layout.root)

    def asset_directory(self, media_type: AssetMediaType, name: str) -> Path:
        directory = _MEDIA_DIRECTORIES.get(media_type)
        if directory is None:
            raise ValueError("Unsupported media type")
        return self.root_path("storage", directory, validate_filename(name))

    def asset_relative_key(self, media_type: AssetMediaType, name: str, filename: str) -> str:
        validate_filename(filename)
        return (Path("storage") / _MEDIA_DIRECTORIES[media_type] / validate_filename(name) / filename).as_posix()

    def directory_name(
        self,
        media_type: AssetMediaType,
        requested: str,
        *,
        occupied: set[str] | frozenset[str] = frozenset(),
    ) -> str:
        base = validate_filename(requested)
        parent = self.root_path("storage", _MEDIA_DIRECTORIES[media_type])
        names = {name.casefold() for name in occupied}
        if parent.exists():
            check_directory(parent)
            names.update(item.name.casefold() for item in parent.iterdir())
        if base.casefold() not in names:
            return base
        suffix = 2
        while True:
            candidate = validate_filename(f"{base} ({suffix})")
            if candidate.casefold() not in names:
                return candidate
            suffix += 1

    def stored_filename(
        self,
        directory: Path,
        original_filename: str,
        *,
        target_extension: str | None = None,
        occupied: set[str] | frozenset[str] = frozenset(),
    ) -> str:
        source_name = validate_filename(Path(original_filename).name)
        directory = validate_path(directory)
        if not within(directory, self.root):
            raise ValueError("Managed file directory is outside storage")
        checked_path(directory)
        if target_extension is not None:
            if not target_extension.startswith(".") or len(target_extension) < 2:
                raise ValueError("Expected a file extension")
            extension = target_extension.lower()
            validate_filename("x" + extension)
            stem = Path(source_name).stem or source_name
        else:
            extension = Path(source_name).suffix
            stem = source_name[: -len(extension)] if extension else source_name
        names = {name.casefold() for name in occupied}
        if directory.exists():
            check_directory(directory)
            names.update(item.name.casefold() for item in directory.iterdir())
        candidate = validate_filename(stem + extension)
        if candidate.casefold() not in names:
            return candidate
        suffix = 2
        while True:
            candidate = validate_filename(f"{stem} ({suffix}){extension}")
            if candidate.casefold() not in names:
                return candidate
            suffix += 1

    def root_path(self, *parts: str) -> Path:
        return checked_path(safe_join(self.root, "/".join(parts)))

    def managed_path(self, relative_key: str) -> Path:
        parts = key_parts(relative_key)
        if len(parts) != 4 or parts[0] != "storage" or parts[1] not in _MEDIA_DIRECTORIES.values():
            raise ValueError("Expected a managed media file key")
        return checked_path(safe_join(self.root, relative_key))

    def staging_path(self, relative_key: str) -> Path:
        parts = key_parts(relative_key)
        if len(parts) < 4 or parts[:3] != ("runtime", "staging", "operations"):
            raise ValueError("Expected an operation staging key")
        operation_id = int(parts[3])
        validate_operation_id(operation_id)
        if parts[3] != str(operation_id):
            raise ValueError("Operation staging key is not canonical")
        if len(parts) != 5:
            raise ValueError("Expected a staging file key")
        return checked_path(safe_join(self.root, relative_key))

    def asset_stage_path(self, relative_key: str) -> Path:
        parts = key_parts(relative_key)
        if (
            len(parts) != 5
            or parts[:3] != ("runtime", "staging", "operations")
            or not (parts[4].startswith("asset-") or parts[4].startswith("remove-asset-"))
        ):
            raise ValueError("Expected an operation-owned Asset directory key")
        operation_id = int(parts[3])
        validate_operation_id(operation_id)
        if parts[3] != str(operation_id):
            raise ValueError("Operation staging key is not canonical")
        return checked_path(safe_join(self.root, relative_key))

    def ensure_directory(self, path: Path) -> None:
        path = validate_path(path)
        if not within(path, self.root):
            raise ValueError("Directory is outside the storage root")
        relative = path.relative_to(self.root)
        current = self.root
        checked_path(current)
        for part in relative.parts:
            current = current / validate_filename(part)
            try:
                current.mkdir()
            except FileExistsError:
                pass
            check_directory(current)

    def relative_key(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def remove_empty_operation_directories(self, directory: Path) -> None:
        stop = self.root / "runtime" / "staging"
        while directory != stop and within(directory, stop):
            check_directory(directory)
            try:
                directory.rmdir()
            except OSError:
                return
            directory = directory.parent

    def remove_empty_asset_directories(self, directory: Path) -> None:
        while directory != self.root and within(directory, self.root):
            check_directory(directory)
            try:
                directory.rmdir()
            except OSError:
                return
            directory = directory.parent

    def new_asset_stage_key(self, operation_id: int, unit_index: int) -> str:
        validate_operation_id(operation_id)
        validate_index(unit_index)
        return (Path("runtime") / "staging" / "operations" / str(operation_id) / f"asset-{unit_index}-{uuid.uuid4().hex}").as_posix()

    def new_operation_stage_key(self, operation_id: int, item_index: int) -> str:
        validate_operation_id(operation_id)
        validate_index(item_index)
        return (Path("runtime") / "staging" / "operations" / str(operation_id) / f"{item_index}-{uuid.uuid4().hex}.part").as_posix()

    def new_asset_removal_stage_key(self, operation_id: int) -> str:
        """Allocate the directory stage key so a service can persist it before moving files."""
        validate_operation_id(operation_id)
        return (Path("runtime") / "staging" / "operations" / str(operation_id) / f"remove-asset-{uuid.uuid4().hex}").as_posix()
