"""Validate relative media keys inside a selected, verified storage location."""

from __future__ import annotations

import os
import stat
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock, RLock
from weakref import WeakValueDictionary

from ...core.filesystem.paths import (
    ensure_no_links,
    join_storage_key,
    parse_storage_key,
    resolve_checked_path,
    validate_storage_filename,
    validate_storage_path,
)
from ...domain.assets import AssetMediaType
from ..library.layout import LibraryStorageLayout

_MEDIA_STORAGE_DIRECTORIES: dict[AssetMediaType, str] = {
    "image": "images",
    "sequence": "sequences",
    "video": "videos",
}
_MAX_SAFE_OPERATION_ID = 2**53 - 1
OPERATION_STAGE_RELATIVE_PATH = Path("staging", "operations")


def validate_media_directory(media_directory_path: Path) -> tuple[Path, os.stat_result]:
    """Require an existing directory without following links along the path.

    Args:
        media_directory_path: Path to inspect without following links.

    Returns:
        The validated local path and the same leaf metadata used to establish its type.
    """
    validated_directory_path = validate_storage_path(media_directory_path)
    media_directory_stat = ensure_no_links(validated_directory_path)
    if media_directory_stat is None or not stat.S_ISDIR(media_directory_stat.st_mode):
        raise NotADirectoryError(validated_directory_path)
    return validated_directory_path, media_directory_stat


def _allocate_storage_name(requested_name_stem: str, storage_file_extension: str, occupied_storage_names: set[str] | frozenset[str]) -> str:
    """Find the first available spelling, numbering collisions from two.

    Args:
        requested_name_stem: Full directory name or source file stem.
        storage_file_extension: Final suffix including the dot, empty for directories and extensionless files.
        occupied_storage_names: Case-folded names already present or reserved by the importer.
    """
    candidate_storage_name = validate_storage_filename(requested_name_stem + storage_file_extension)
    collision_suffix_index = 2
    while candidate_storage_name.casefold() in occupied_storage_names:
        candidate_storage_name = validate_storage_filename(f"{requested_name_stem} ({collision_suffix_index}){storage_file_extension}")
        collision_suffix_index += 1
    return candidate_storage_name


def validate_operation_id(media_operation_id: int) -> None:
    """Require a positive operation ID representable by the client.

    Args:
        media_operation_id: Persistent operation responsible for this stage.
    """
    if (
        isinstance(media_operation_id, bool)
        or not isinstance(media_operation_id, int)
        or not 1 <= media_operation_id <= _MAX_SAFE_OPERATION_ID
    ):
        raise ValueError("Invalid operation ID")


def validate_operation_item_index(operation_item_index: int) -> None:
    """Reject negative and non-integer staging positions.

    Args:
        operation_item_index: Zero-based input position.
    """
    if isinstance(operation_item_index, bool) or not isinstance(operation_item_index, int) or operation_item_index < 0:
        raise ValueError("Invalid operation item index")


def validate_operation_stage_parts(storage_key_components: tuple[str, ...]) -> None:
    """Require a canonical operation scope and a single child.

    Args:
        storage_key_components: Individually validated storage key components.
    """
    if len(storage_key_components) != 4 or storage_key_components[:2] != OPERATION_STAGE_RELATIVE_PATH.parts:
        raise ValueError("Expected an operation staging key")
    media_operation_id = int(storage_key_components[2])
    validate_operation_id(media_operation_id)
    if storage_key_components[2] != str(media_operation_id):
        raise ValueError("Operation staging key is not canonical")


def validate_asset_stage_parts(storage_key_components: tuple[str, ...]) -> None:
    """Require a directory reserved for asset publication or removal.

    Args:
        storage_key_components: Individually validated storage key components.
    """
    validate_operation_stage_parts(storage_key_components)
    if not storage_key_components[3].startswith(("asset-", "remove-asset-")):
        raise ValueError("Expected an operation-owned Asset directory key")


class ManagedMediaPaths:
    """Resolve managed asset and staging paths within one verified storage layout."""

    def __init__(self, library_storage_layout: LibraryStorageLayout, *,
                 location_root_provider: Callable[[int], Path] | None = None,
                 storage_location_id: int = 1) -> None:
        """Bind managed paths to a checked library root.

        Args:
            library_storage_layout: Directory layout of the active library.
            location_root_provider: Resolve a registered directory against its live disk.
            storage_location_id: Destination or source location for relative operations.
        """
        self.library_storage_layout = library_storage_layout
        self._asset_locks_by_id: WeakValueDictionary[int, RLock] = WeakValueDictionary()
        self._asset_registry_lock = Lock()
        self.location_root_provider = location_root_provider
        self.storage_location_id = storage_location_id
        self.library_storage_root = resolve_checked_path(location_root_provider(storage_location_id)
                                                         if location_root_provider else library_storage_layout.library_root_path)

    def bind_storage_location(self, storage_location_id: int) -> ManagedMediaPaths:
        """Isolate file operations for one location without redirecting concurrent requests.

        Args:
            storage_location_id: Catalog identifier carried by the asset or work item.
        """
        if not self.location_root_provider:
            if self.storage_location_id != storage_location_id:
                raise ValueError("Unknown storage location")
            return self
        scoped_media_paths = ManagedMediaPaths(self.library_storage_layout, location_root_provider=self.location_root_provider,
                                 storage_location_id=storage_location_id)
        scoped_media_paths._asset_locks_by_id = self._asset_locks_by_id
        scoped_media_paths._asset_registry_lock = self._asset_registry_lock
        return scoped_media_paths

    @contextmanager
    def acquire_asset_files(self, target_asset_id: int) -> Iterator[None]:
        """Serialize file handoffs with actual reads, without pinning independent NPY results.

        Args:
            target_asset_id: Library identity common to all members of a sequence.

        Yields:
            Control while a reader or publisher owns the selected asset files.
        """
        with self._asset_registry_lock:
            asset_access_lock = self._asset_locks_by_id.setdefault(target_asset_id, RLock())
        with asset_access_lock:
            yield

    def verify_location_root(self) -> None:
        """Prevent writes through stale bindings after disconnect or reassignment."""
        if self.location_root_provider and self.location_root_provider(self.storage_location_id) != self.library_storage_root:
            raise ValueError("Location moved during operation")

    def resolve_asset_directory(self, asset_media_type: AssetMediaType, asset_directory_name: str) -> Path:
        """Resolve a single asset under its media category without creating it.

        Args:
            asset_media_type: Category that determines the managed parent.
            asset_directory_name: Exact spelling of the registered asset directory.
        """
        category_directory_name = _MEDIA_STORAGE_DIRECTORIES.get(asset_media_type)
        if category_directory_name is None:
            raise ValueError("Unsupported media type")
        return self._resolve_validated_components(("storage", category_directory_name, validate_storage_filename(asset_directory_name)))

    def build_asset_relative_key(self, asset_media_type: AssetMediaType, asset_directory_name: str, asset_file_name: str) -> str:
        """Build the persisted key for one registered asset member.

        Args:
            asset_media_type: Category that determines the managed parent.
            asset_directory_name: Exact spelling of the registered asset directory.
            asset_file_name: Registered name of one member.
        """
        validate_storage_filename(asset_file_name)
        return (
            Path("storage")
            / _MEDIA_STORAGE_DIRECTORIES[asset_media_type]
            / validate_storage_filename(asset_directory_name)
            / asset_file_name
        ).as_posix()

    def resolve_asset_parent(self, asset_media_type: AssetMediaType) -> Path:
        """Resolve the storage parent for the selected media category.

        Args:
            asset_media_type: Category that determines the managed parent.
        """
        return self.resolve_library_path("storage", _MEDIA_STORAGE_DIRECTORIES[asset_media_type])

    def list_asset_directory_names(self, asset_media_type: AssetMediaType) -> set[str]:
        """Collect case-folded names already occupied in the asset parent.

        Args:
            asset_media_type: Category that determines the managed parent.
        """
        asset_parent_dir = self.resolve_asset_parent(asset_media_type)
        if not asset_parent_dir.exists():
            return set()
        validate_media_directory(asset_parent_dir)
        return {media_directory_item.name.casefold() for media_directory_item in asset_parent_dir.iterdir()}

    @staticmethod
    def allocate_asset_directory_name(requested_directory_name: str, *, occupied_storage_names: set[str]) -> str:
        """Choose the first unoccupied directory name without touching disk.

        Args:
            requested_directory_name: Preferred folder name before resolving import collisions.
            occupied_storage_names: Case-folded names already reserved by other items.
        """
        return _allocate_storage_name(requested_directory_name.strip(), "", occupied_storage_names)

    @staticmethod
    def allocate_stored_filename(
        original_file_name: str,
        *,
        target_file_extension: str | None = None,
        occupied_storage_names: set[str] | frozenset[str] = frozenset(),
    ) -> str:
        """Preserve the source stem and resolve collisions before the suffix.

        Args:
            original_file_name: Name supplied by the import source.
            target_file_extension: Optional extension selected by the converter.
            occupied_storage_names: Case-folded names already reserved by other items.
        """
        source_file_path = Path(original_file_name)
        stored_file_extension = source_file_path.suffix
        if target_file_extension is not None:
            validate_storage_filename(source_file_path.name)
            if not target_file_extension.startswith(".") or len(target_file_extension) < 2:
                raise ValueError("Expected a file extension")
            stored_file_extension = target_file_extension.lower()
            validate_storage_filename("x" + stored_file_extension)
        return _allocate_storage_name(source_file_path.stem, stored_file_extension, occupied_storage_names)

    def resolve_library_path(self, *storage_key_components: str) -> Path:
        """Resolve slash-separated keys within the current library.

        Args:
            *storage_key_components: Key segments supplied by the storage operation.
        """
        return join_storage_key(self.library_storage_root, "/".join(storage_key_components))

    def _resolve_validated_components(self, storage_key_components: tuple[str, ...]) -> Path:
        """Join validated components and check the live ancestry for links.

        Args:
            storage_key_components: Individually validated storage key components.
        """
        self.verify_location_root()
        resolved_storage_path = self.library_storage_root.joinpath(*storage_key_components)
        ensure_no_links(resolved_storage_path)
        return resolved_storage_path

    def resolve_managed_file_path(self, storage_relative_key: str) -> Path:
        """Resolve a registered file key and reject non-media namespaces.

        Args:
            storage_relative_key: Slash-separated path relative to the library.
        """
        storage_key_components = parse_storage_key(storage_relative_key)
        if (
            len(storage_key_components) != 4
            or storage_key_components[0] != "storage"
            or storage_key_components[1] not in _MEDIA_STORAGE_DIRECTORIES.values()
        ):
            raise ValueError("Expected a managed media file key")
        return self._resolve_validated_components(storage_key_components)

    def resolve_stage_destination(self, storage_relative_key: str) -> tuple[Path, bool]:
        """Return the checked target and whether the operation parent may need creation.

        Args:
            storage_relative_key: Slash-separated path relative to the library.
        """
        storage_key_components = parse_storage_key(storage_relative_key)
        if len(storage_key_components) == 5 and storage_key_components[3].startswith("asset-"):
            validate_operation_stage_parts(storage_key_components[:-1])
            return self._resolve_validated_components(storage_key_components), False
        validate_operation_stage_parts(storage_key_components)
        return self._resolve_validated_components(storage_key_components), True

    def resolve_operation_stage_path(self, storage_relative_key: str) -> Path:
        """Resolve a single file in an operation staging directory.

        Args:
            storage_relative_key: Slash-separated path relative to the library.
        """
        storage_key_components = parse_storage_key(storage_relative_key)
        validate_operation_stage_parts(storage_key_components)
        return self._resolve_validated_components(storage_key_components)

    def resolve_asset_stage_path(self, storage_relative_key: str) -> Path:
        """Resolve the private directory of an asset publication or removal.

        Args:
            storage_relative_key: Slash-separated path relative to the library.
        """
        storage_key_components = parse_storage_key(storage_relative_key)
        validate_asset_stage_parts(storage_key_components)
        return self._resolve_validated_components(storage_key_components)

    def ensure_media_directory(self, media_directory_path: Path) -> None:
        """Create missing components under the library and reject redirected parents.

        Args:
            media_directory_path: Path to inspect without following links.
        """
        self.verify_location_root()
        media_directory_path = validate_storage_path(media_directory_path)
        directory_relative_path = media_directory_path.relative_to(self.library_storage_root)
        if media_directory_path.is_dir():
            validate_media_directory(media_directory_path)
            return
        current_directory_path = self.library_storage_root
        resolve_checked_path(current_directory_path)
        for storage_key_component in directory_relative_path.parts:
            current_directory_path = current_directory_path / storage_key_component
            try:
                current_directory_path.mkdir()
            except FileExistsError:
                pass
            validate_media_directory(current_directory_path)

    def build_storage_relative_key(self, managed_entry_path: Path) -> str:
        """Convert a library path to a slash-separated storage key.

        Args:
            managed_entry_path: Path to inspect without following links.
        """
        return managed_entry_path.relative_to(self.library_storage_root).as_posix()

    def remove_empty_parent_directories(self, cleanup_start_dir: Path, *, is_operation_stage: bool) -> None:
        """Remove empty parents up to the staging or library boundary, leaving that boundary intact.

        Args:
            cleanup_start_dir: Directory to inspect or clean.
            is_operation_stage: Stop at the staging boundary instead of the library root.
        """
        self.verify_location_root()
        cleanup_boundary_root = self.library_storage_root / "staging" if is_operation_stage else self.library_storage_root
        while cleanup_start_dir != cleanup_boundary_root and cleanup_start_dir.is_relative_to(cleanup_boundary_root):
            validate_media_directory(cleanup_start_dir)
            try:
                cleanup_start_dir.rmdir()
            except OSError:
                return
            cleanup_start_dir = cleanup_start_dir.parent

    def allocate_asset_stage_key(self, media_operation_id: int, operation_unit_index: int) -> str:
        """Reserve a unique key for a publication unit without creating files.

        Args:
            media_operation_id: Persistent operation responsible for this stage.
            operation_unit_index: Zero-based publication unit.
        """
        validate_operation_id(media_operation_id)
        validate_operation_item_index(operation_unit_index)
        return (OPERATION_STAGE_RELATIVE_PATH / str(media_operation_id) / f"asset-{operation_unit_index}-{uuid.uuid4().hex}").as_posix()

    def allocate_operation_stage_key(self, media_operation_id: int, operation_item_index: int) -> str:
        """Build a unique staging key for a single operation item.

        Args:
            media_operation_id: Persistent operation responsible for this stage.
            operation_item_index: Zero-based input position.
        """
        validate_operation_id(media_operation_id)
        validate_operation_item_index(operation_item_index)
        return (OPERATION_STAGE_RELATIVE_PATH / str(media_operation_id) / f"{operation_item_index}-{uuid.uuid4().hex}.part").as_posix()

    def allocate_removal_stage_key(self, media_operation_id: int) -> str:
        """Allocate the directory stage key so a service can persist it before moving files.

        Args:
            media_operation_id: Persistent operation responsible for this stage.
        """
        validate_operation_id(media_operation_id)
        return (OPERATION_STAGE_RELATIVE_PATH / str(media_operation_id) / f"remove-asset-{uuid.uuid4().hex}").as_posix()
