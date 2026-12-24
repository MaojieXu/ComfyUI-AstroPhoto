"""Private staging, publication, and disposable working files for one node."""

from dataclasses import dataclass, field
from pathlib import Path

from ...core.filesystem.operations import rename_without_replacement
from ...core.filesystem.paths import join_storage_key, resolve_checked_path
from .cache import label, remove


class NodeDisk:
    """Own the disposable files below one node's cache directory."""

    def __init__(self, root: Path):
        """Bind cache operations to one node directory."""
        self.root = root

    def working_path(self, generation: int, port: str) -> Path:
        """Resolve the location of a reusable working file."""
        return join_storage_key(self.root, f"working/{generation}/{label(port)}.fits")

    def working_stage(self, token: int) -> Path:
        """Allocate a staging location for a working file."""
        stage = join_storage_key(self.root, f"temp/working-{token}/image.fits")
        stage.parent.mkdir(parents=True)
        return stage

    def publish_working(self, source: Path, generation: int, port: str) -> Path:
        """Make a prepared working file available for reuse."""
        target = self.working_path(generation, port)
        target.parent.mkdir(parents=True, exist_ok=True)
        rename_without_replacement(source, target)
        return target

    @staticmethod
    def _remove(path: Path) -> None:
        """Remove a cache entry within the node's directory."""
        path = resolve_checked_path(path)
        if path.is_file():
            path.unlink()
        elif path.exists():
            remove(path)

    def remove_working(self, generation: int, port: str) -> None:
        """Remove the selected reusable working file."""
        target = self.working_path(generation, port)
        self._remove(target)
        for directory in (target.parent, target.parent.parent):
            if directory == self.root:
                break
            try:
                resolve_checked_path(directory).rmdir()
            except OSError:
                break

    @staticmethod
    def clean_stage(path: Path) -> None:
        """Remove staging files belonging to this node."""
        NodeDisk._remove(path)
        for directory in (path.parent, path.parent.parent):
            try:
                resolve_checked_path(directory).rmdir()
            except OSError:
                break


@dataclass
class Work:
    """Keep staged node outputs together until publication or cleanup."""

    root: Path
    ports: dict[str, str] = field(default_factory=dict)

    def output(self, port: str, relative: str) -> Path:
        """Resolve a staged output file for the requested result."""
        if port in self.ports:
            raise ValueError("Duplicate result port")
        path = join_storage_key(self.root / "files", relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.ports[port] = relative
        return path

    def size(self) -> int:
        """Measure staged result bytes for cache accounting."""
        if not self.ports:
            raise ValueError("No result ports")
        total = 0
        for relative in self.ports.values():
            path = join_storage_key(self.root / "files", relative)
            if not path.is_file():
                raise ValueError("Missing result file")
            total += path.stat().st_size
        return total

    def publish(self, target: Path) -> None:
        """Publish the completed outputs in the node cache."""
        resolve_checked_path(target).parent.mkdir(exist_ok=True)
        rename_without_replacement(self.root / "files", target)

    def clean(self) -> None:
        """Release staged outputs that have not been published."""
        remove(self.root)
        if not any(self.root.parent.iterdir()):
            self.root.parent.rmdir()
