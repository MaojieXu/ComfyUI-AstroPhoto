"""Prove canvas directory ownership before reuse, retirement or crash cleanup."""

from dataclasses import dataclass
from pathlib import Path

from ...core.filesystem.operations import read_json_document, write_atomic_json
from ...core.filesystem.paths import resolve_checked_path
from ..media.identity import read_media_directory_identity, read_regular_file_stat
from .cache import ensure_cache_directory, remove_cache_tree, resolve_owned_cache_paths

_CACHE_MARKER_MAX_BYTES = 4096


@dataclass(frozen=True,slots=True)
class CanvasCacheRootBinding:
    """Own session directories under a verified cache location, never its siblings."""

    cache_root_path: Path
    library_instance_id: str
    storage_location_id: int

    def _read_marker_coordinates(self, canvas_directory_path: Path) -> tuple[Path,dict]:
        """Derive marker coordinates from the live directory without relying on its title.

        Args:
            canvas_directory_path: Existing direct child of the cache directory.
        """
        resolve_owned_cache_paths(self.cache_root_path,canvas_directory_path)
        if canvas_directory_path.parent != self.cache_root_path:
            raise ValueError("Invalid cache directory")
        canvas_directory_identity = read_media_directory_identity(canvas_directory_path)
        cache_marker_path = resolve_checked_path(self.cache_root_path/f".canvas-{canvas_directory_identity.storage_file_number}.json")
        return cache_marker_path, {
            "library":self.library_instance_id, "location":self.storage_location_id,
            "directory":canvas_directory_identity.encode_directory_identity(),
        }

    def verify_canvas_ownership(self, canvas_directory_path: Path) -> Path:
        """Check the original disk, directory and library prior to destructive changes.

        Args:
            canvas_directory_path: Canvas being renamed, written or removed.
        """
        cache_marker_path,expected_marker_fields = self._read_marker_coordinates(canvas_directory_path)
        read_regular_file_stat(cache_marker_path,is_single_link_required=True)
        if read_json_document(cache_marker_path,maximum_document_bytes=_CACHE_MARKER_MAX_BYTES) != expected_marker_fields:
            raise ValueError("Unowned cache directory")
        return cache_marker_path

    def ensure_canvas_directory(self, canvas_directory_path: Path, previous_canvas_path: Path | None = None) -> None:
        """Reuse a verified canvas or publish a marker before attaching nodes.

        Args:
            canvas_directory_path: Target canvas inside this cache.
            previous_canvas_path: Previous spelling on a canvas rename.
        """
        if previous_canvas_path and previous_canvas_path.name != canvas_directory_path.name and previous_canvas_path.is_dir():
            self.verify_canvas_ownership(previous_canvas_path)
            ensure_cache_directory(canvas_directory_path,previous_canvas_path)
            return
        if canvas_directory_path.exists():
            self.verify_canvas_ownership(canvas_directory_path)
            return
        resolve_owned_cache_paths(self.cache_root_path,canvas_directory_path)
        canvas_directory_path.mkdir()
        cache_marker_path,cache_marker_fields = self._read_marker_coordinates(canvas_directory_path)
        write_atomic_json(cache_marker_path,cache_marker_fields,should_replace_destination=False)

    def remove_canvas_directory(self, canvas_directory_path: Path) -> None:
        """Keep the ownership marker until the last file has been removed.

        Args:
            canvas_directory_path: Registered canvas on this volume.
        """
        if not canvas_directory_path.exists():
            return
        cache_marker_path = self.verify_canvas_ownership(canvas_directory_path)
        remove_cache_tree(self.cache_root_path,canvas_directory_path)
        cache_marker_path.unlink()

    def clear_prior_session(self) -> None:
        """Retire only marked directories left by the previous exclusive library owner."""
        ensure_cache_directory(self.cache_root_path)
        for previous_canvas_path in self.cache_root_path.iterdir():
            if not previous_canvas_path.is_dir():
                continue
            try:
                self.verify_canvas_ownership(previous_canvas_path)
            except (ValueError, FileNotFoundError,TypeError):
                continue
            self.remove_canvas_directory(previous_canvas_path)
