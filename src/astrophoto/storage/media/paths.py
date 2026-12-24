"""Validate managed keys, resolve paths and allocate names under a single storage root."""

from __future__ import annotations

import uuid
from pathlib import Path

from ...core.filesystem.paths import (
    ensure_no_links,
    join_storage_key,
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
_MAX_OPERATION_ID = 9_007_199_254_740_991


def validate_media_directory(media_directory_path: Path) -> Path:
    """Reject links and require an existing directory before use.

    Args:
        media_directory_path: Path to inspect without following links.
    """
    media_directory_path = resolve_checked_path(media_directory_path)
    if not media_directory_path.is_dir():
        raise NotADirectoryError(media_directory_path)
    return media_directory_path


def parse_storage_key(storage_relative_key: str) -> tuple[str, ...]:
    """Split a root-relative key and reject unsafe or empty names.

    Args:
        storage_relative_key: Slash-separated path relative to the library.
    """
    if not isinstance(storage_relative_key, str):
        raise ValueError("Expected a root-relative key")
    storage_key_components = tuple(storage_relative_key.split("/"))
    for storage_key_component in storage_key_components:
        validate_storage_filename(storage_key_component)
    return storage_key_components


def validate_operation_id(media_operation_id: int) -> None:
    """Require a positive operation ID representable by the client.

    Args:
        media_operation_id: Persistent operation responsible for this stage.
    """
    if isinstance(media_operation_id, bool) or not isinstance(media_operation_id, int) or not 1 <= media_operation_id <= _MAX_OPERATION_ID:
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
    if len(storage_key_components) != 5 or storage_key_components[:3] != ("runtime", "staging", "operations"):
        raise ValueError("Expected an operation staging key")
    media_operation_id = int(storage_key_components[3])
    validate_operation_id(media_operation_id)
    if storage_key_components[3] != str(media_operation_id):
        raise ValueError("Operation staging key is not canonical")


def validate_asset_stage_parts(storage_key_components: tuple[str, ...]) -> None:
    """Require a directory reserved for asset publication or removal.

    Args:
        storage_key_components: Individually validated storage key components.
    """
    validate_operation_stage_parts(storage_key_components)
    if not storage_key_components[4].startswith(("asset-", "remove-asset-")):
        raise ValueError("Expected an operation-owned Asset directory key")


class ManagedMediaPaths:
    """Resolve managed asset and staging paths within one verified storage layout."""

    def __init__(self, library_storage_layout: LibraryStorageLayout) -> None:
        """Bind managed paths to a checked library root.

        Args:
            library_storage_layout: Directory layout of the active library.
        """
        self.library_storage_layout = library_storage_layout
        self.library_storage_root = resolve_checked_path(library_storage_layout.library_root_path)

    def resolve_asset_directory(self, asset_media_type: AssetMediaType, asset_directory_name: str) -> Path:
        """Resolve a single asset under its media category without creating it.

        Args:
            asset_media_type: Category that determines the managed parent.
            asset_directory_name: Exact spelling of the registered asset directory.
        """
        media_category_dir = _MEDIA_STORAGE_DIRECTORIES.get(asset_media_type)
        if media_category_dir is None:
            raise ValueError("Unsupported media type")
        return self._resolve_validated_components(("storage", media_category_dir, validate_storage_filename(asset_directory_name)))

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
        requested_base_name = validate_storage_filename(requested_directory_name.strip())
        if requested_base_name.casefold() not in occupied_storage_names:
            return requested_base_name
        collision_suffix_index = 2
        while True:
            candidate_storage_name = validate_storage_filename(f"{requested_base_name} ({collision_suffix_index})")
            if candidate_storage_name.casefold() not in occupied_storage_names:
                return candidate_storage_name
            collision_suffix_index += 1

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
        source_file_name = validate_storage_filename(Path(original_file_name).name)
        if target_file_extension is not None:
            if not target_file_extension.startswith(".") or len(target_file_extension) < 2:
                raise ValueError("Expected a file extension")
            stored_file_extension = target_file_extension.lower()
            validate_storage_filename("x" + stored_file_extension)
            source_file_stem = Path(source_file_name).stem or source_file_name
        else:
            stored_file_extension = Path(source_file_name).suffix
            source_file_stem = source_file_name[: -len(stored_file_extension)] if stored_file_extension else source_file_name
        candidate_storage_name = validate_storage_filename(source_file_stem + stored_file_extension)
        if candidate_storage_name.casefold() not in occupied_storage_names:
            return candidate_storage_name
        collision_suffix_index = 2
        while True:
            candidate_storage_name = validate_storage_filename(f"{source_file_stem} ({collision_suffix_index}){stored_file_extension}")
            if candidate_storage_name.casefold() not in occupied_storage_names:
                return candidate_storage_name
            collision_suffix_index += 1

    def resolve_library_path(self, *storage_key_components: str) -> Path:
        """Resolve slash-separated keys within the current library."""
        return join_storage_key(self.library_storage_root, "/".join(storage_key_components))

    def _resolve_validated_components(self, storage_key_components: tuple[str, ...]) -> Path:
        """Join validated components and check the live ancestry for links.

        Args:
            storage_key_components: Individually validated storage key components.
        """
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
        if len(storage_key_components) == 6 and storage_key_components[4].startswith("asset-"):
            validate_asset_stage_parts(storage_key_components[:-1])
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
        cleanup_boundary_root = self.library_storage_root / "runtime" / "staging" if is_operation_stage else self.library_storage_root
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
        return (
            Path("runtime") / "staging" / "operations" / str(media_operation_id) / f"asset-{operation_unit_index}-{uuid.uuid4().hex}"
        ).as_posix()

    def allocate_operation_stage_key(self, media_operation_id: int, operation_item_index: int) -> str:
        """Build a unique staging key for a single operation item.

        Args:
            media_operation_id: Persistent operation responsible for this stage.
            operation_item_index: Zero-based input position.
        """
        validate_operation_id(media_operation_id)
        validate_operation_item_index(operation_item_index)
        return (
            Path("runtime") / "staging" / "operations" / str(media_operation_id) / f"{operation_item_index}-{uuid.uuid4().hex}.part"
        ).as_posix()

    def allocate_removal_stage_key(self, media_operation_id: int) -> str:
        """Allocate the directory stage key so a service can persist it before moving files.

        Args:
            media_operation_id: Persistent operation responsible for this stage.
        """
        validate_operation_id(media_operation_id)
        return (Path("runtime") / "staging" / "operations" / str(media_operation_id) / f"remove-asset-{uuid.uuid4().hex}").as_posix()
