"""Windows directory operations confined to the application's disposable cache."""

import re
import shutil
from pathlib import Path
from urllib.parse import unquote

from ..core.files import rename_noreplace
from ..core.paths import checked_path, validate_filename

_NODE = re.compile(r"(.+) #([0-9]+(?:\.[0-9]+)*)")


def label(name: str) -> str:
    # Escape literal percent too, so "a/b" and "a%2Fb" stay distinct.
    value = re.sub(r'[<>:"/\\|?*%\x00-\x1f]|[ .]+$', lambda m: "".join(f"%{ord(c):02X}" for c in m[0]), name)
    try:
        return validate_filename(value)
    except ValueError:
        # Windows device names such as CON and AUX.txt.
        return f"%{ord(value[0]):02X}" + value[1:]


def remove(path: Path) -> None:
    # Never follow a link or junction in the cache tree.
    checked_path(path)
    if not path.exists():
        return
    for child in path.rglob("*"):
        if child.is_symlink() or child.is_junction():
            raise ValueError("Unexpected link in cache")
    shutil.rmtree(path)


def ensure(path: Path, previous: Path | None = None) -> None:
    checked_path(path)
    if previous is not None and previous.name != path.name and checked_path(previous).is_dir():
        rename_noreplace(previous, path)
    else:
        path.mkdir(exist_ok=True)


def node_directories(canvas: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for entry in canvas.iterdir():
        match = _NODE.fullmatch(entry.name)
        if match and entry.is_dir():
            key = match[2]
            if key in found:
                raise ValueError("Ambiguous cache node identifier")
            found[key] = entry
    return found


def inventory(root: Path) -> dict[str, dict[str, str]]:
    result = {}
    for canvas in sorted(checked_path(root).iterdir()):
        if canvas.is_dir():
            nodes = node_directories(checked_path(canvas))
            result[unquote(canvas.name)] = {key: unquote(path.name.rsplit(" #", 1)[0]) for key, path in sorted(nodes.items())}
    return result
