"""Private staging, publication, and disposable reduced files for one node."""

from dataclasses import dataclass, field
from pathlib import Path

from ..core.files import rename_noreplace
from ..core.paths import checked_path, safe_join
from .cache import label, remove


class NodeDisk:
    """Own the disposable files below one node's cache directory."""

    def __init__(self, root: Path):
        self.root = root

    def reduced_path(self, generation: int, port: str, factor: int) -> Path:
        return safe_join(self.root, f"reduced/{generation}/{label(port)}/{factor}.fits")

    def reduced_stage(self, token: int) -> Path:
        return safe_join(self.root, f"temp/reduced-{token}.fits")

    def publish_reduced(self, source: Path, generation: int, port: str, factor: int) -> Path:
        target = self.reduced_path(generation, port, factor)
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

    def remove_reduced(self, generation: int, port: str, factor: int) -> None:
        target = self.reduced_path(generation, port, factor)
        self._remove(target)
        for directory in (target.parent, target.parent.parent, target.parent.parent.parent):
            if directory == self.root:
                break
            try:
                checked_path(directory).rmdir()
            except OSError:
                break

    @staticmethod
    def clean_stage(path: Path) -> None:
        NodeDisk._remove(path)
        try:
            checked_path(path.parent).rmdir()
        except OSError:
            pass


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
