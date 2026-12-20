"""Private staging and one-directory publication of a node's declared ports."""

from dataclasses import dataclass, field
from pathlib import Path

from ..core.files import rename_noreplace
from ..core.paths import checked_path, safe_join
from .cache import remove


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
