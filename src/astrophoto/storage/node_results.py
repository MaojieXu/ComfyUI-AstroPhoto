"""Private staging, publication, and disposable working files for one node."""

from dataclasses import dataclass, field
from pathlib import Path

from ..core.files import rename_noreplace
from ..core.paths import checked_path, safe_join
from .cache import label, remove


class NodeDisk:
    """Own the disposable files below one node's cache directory."""

    def __init__(self, root: Path):
        self.root = root

    def working_path(self, generation: int, port: str) -> Path:
        return safe_join(self.root, f"working/{generation}/{label(port)}.fits")

    def working_stage(self, token: int) -> Path:
        stage = safe_join(self.root, f"temp/working-{token}/image.fits")
        stage.parent.mkdir(parents=True)
        return stage

    def publish_working(self, source: Path, generation: int, port: str) -> Path:
        target = self.working_path(generation, port)
        target.parent.mkdir(parents=True, exist_ok=True)
        rename_noreplace(source, target)
        return target

    @staticmethod
    def _remove(path: Path) -> None:
        path = checked_path(path)
        if path.is_file():
            path.unlink()
        elif path.exists():
            remove(path)

    def remove_working(self, generation: int, port: str) -> None:
        target = self.working_path(generation, port)
        self._remove(target)
        for directory in (target.parent, target.parent.parent):
            if directory == self.root:
                break
            try:
                checked_path(directory).rmdir()
            except OSError:
                break

    @staticmethod
    def clean_stage(path: Path) -> None:
        NodeDisk._remove(path)
        for directory in (path.parent, path.parent.parent):
            try:
                checked_path(directory).rmdir()
            except OSError:
                break


@dataclass
class Work:
    root: Path
    ports: dict[str, str] = field(default_factory=dict)

    def output(self, port: str, relative: str) -> Path:
        if port in self.ports:
            raise ValueError("Duplicate result port")
        path = safe_join(self.root / "files", relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.ports[port] = relative
        return path

    def size(self) -> int:
        if not self.ports:
            raise ValueError("No result ports")
        total = 0
        for relative in self.ports.values():
            path = safe_join(self.root / "files", relative)
            if not path.is_file():
                raise ValueError("Missing result file")
            total += path.stat().st_size
        return total

    def publish(self, target: Path) -> None:
        checked_path(target).parent.mkdir(exist_ok=True)
        rename_noreplace(self.root / "files", target)

    def clean(self) -> None:
        remove(self.root)
        if not any(self.root.parent.iterdir()):
            self.root.parent.rmdir()
