"""Validate managed keys, resolve paths and allocate names under a single storage root."""

from __future__ import annotations

import uuid
from pathlib import Path

from ...core.filesystem.paths import join_storage_key, resolve_checked_path, validate_storage_filename, validate_storage_path
from ...domain.assets import AssetMediaType
from ..library.layout import StorageLayout

_MEDIA_DIRECTORIES: dict[AssetMediaType, str] = {
    "image": "images",
    "sequence": "sequences",
    "video": "videos",
}
_MAX_ASSET_ID = 9_007_199_254_740_991


def check_directory(path: Path) -> None:
    resolve_checked_path(path)
    if not path.is_dir():
        raise NotADirectoryError(path)


def key_parts(relative_key: str) -> tuple[str, ...]:
    if not isinstance(relative_key, str) or "\\" in relative_key or ":" in relative_key:
        raise ValueError("Expected a root-relative key")
    parts = tuple(relative_key.split("/"))
    if any(not part or part in (".", "..") for part in parts):
        raise ValueError("Invalid root-relative key")
    for part in parts:
        validate_storage_filename(part)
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


def validate_asset_stage_parts(parts: tuple[str, ...]) -> None:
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


class ManagedMediaFiles:
    """Resolve managed asset and staging paths within one verified storage layout."""

    def __init__(self, layout: StorageLayout) -> None:
        self.layout = layout
        self.root = resolve_checked_path(layout.root)

    def asset_directory(self, media_type: AssetMediaType, name: str) -> Path:
        directory = _MEDIA_DIRECTORIES.get(media_type)
        if directory is None:
            raise ValueError("Unsupported media type")
        return self.root_path("storage", directory, validate_storage_filename(name))

    def asset_relative_key(self, media_type: AssetMediaType, name: str, filename: str) -> str:
        validate_storage_filename(filename)
        return (Path("storage") / _MEDIA_DIRECTORIES[media_type] / validate_storage_filename(name) / filename).as_posix()

    def asset_parent(self, media_type: AssetMediaType) -> Path:
        return self.root_path("storage", _MEDIA_DIRECTORIES[media_type])

    def directory_names(self, media_type: AssetMediaType) -> set[str]:
        parent = self.asset_parent(media_type)
        if not parent.exists():
            return set()
        check_directory(parent)
        return {item.name.casefold() for item in parent.iterdir()}

    @staticmethod
    def directory_name(requested: str, *, occupied: set[str]) -> str:
        base = validate_storage_filename(requested.strip())
        names = occupied
        if base.casefold() not in names:
            return base
        suffix = 2
        while True:
            candidate = validate_storage_filename(f"{base} ({suffix})")
            if candidate.casefold() not in names:
                return candidate
            suffix += 1

    @staticmethod
    def stored_filename(
        original_filename: str,
        *,
        target_extension: str | None = None,
        occupied: set[str] | frozenset[str] = frozenset(),
    ) -> str:
        source_name = validate_storage_filename(Path(original_filename).name)
        if target_extension is not None:
            if not target_extension.startswith(".") or len(target_extension) < 2:
                raise ValueError("Expected a file extension")
            extension = target_extension.lower()
            validate_storage_filename("x" + extension)
            stem = Path(source_name).stem or source_name
        else:
            extension = Path(source_name).suffix
            stem = source_name[: -len(extension)] if extension else source_name
        names = occupied
        candidate = validate_storage_filename(stem + extension)
        if candidate.casefold() not in names:
            return candidate
        suffix = 2
        while True:
            candidate = validate_storage_filename(f"{stem} ({suffix}){extension}")
            if candidate.casefold() not in names:
                return candidate
            suffix += 1

    def root_path(self, *parts: str) -> Path:
        return join_storage_key(self.root, "/".join(parts))

    def managed_path(self, relative_key: str) -> Path:
        parts = key_parts(relative_key)
        if len(parts) != 4 or parts[0] != "storage" or parts[1] not in _MEDIA_DIRECTORIES.values():
            raise ValueError("Expected a managed media file key")
        return join_storage_key(self.root, relative_key)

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
        return join_storage_key(self.root, relative_key)

    def asset_stage_path(self, relative_key: str) -> Path:
        parts = key_parts(relative_key)
        validate_asset_stage_parts(parts)
        return join_storage_key(self.root, relative_key)

    def ensure_directory(self, path: Path) -> None:
        path = validate_storage_path(path)
        if not within(path, self.root):
            raise ValueError("Directory is outside the storage root")
        relative = path.relative_to(self.root)
        if path.is_dir():
            check_directory(path)
            return
        current = self.root
        resolve_checked_path(current)
        for part in relative.parts:
            current = current / validate_storage_filename(part)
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
