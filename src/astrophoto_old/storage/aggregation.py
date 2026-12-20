"""Prepare immutable-source file sets for a downstream directory consumer."""

import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from ..core.config import read_json, write_json_atomically
from ..core.errors import StorageError
from .manager import choose_space, fingerprint, source_stat, stage_copy
from .paths import checked_path

logger = logging.getLogger(__name__)


def omitted_members(folder: Path, root: Path) -> list[str]:
    """Only read reserved names from a leased workflow output, never from user folders."""
    if not folder.is_relative_to(root):
        return []
    parts = folder.relative_to(root).parts
    if len(parts) != 6 or parts[2:4] != ("execution", "data"):
        return []
    manifest = folder.parent / "omitted.json"
    if not manifest.exists():
        return []
    names = read_json(manifest).get("names")
    if not isinstance(names, list) or any(
        not isinstance(n, str) or n in ("", ".", "..") or Path(n).name != n or ":" in n for n in names
    ):
        raise StorageError("INVALID_RESPONSE", f"Invalid skipped file names for {folder.name}")
    return names


def collect_files(entries, checkpoint=lambda: None, *, omitted=()):
    """Expand directories one level only, keeping input order and dropping repeats."""
    files = []
    seen = set()
    for value in entries:
        checkpoint()
        path = checked_path(value)
        if path.is_dir():
            candidates = [child for child in path.iterdir() if child.is_file()]
            candidates.extend(item for item in omitted if item.parent == path)
            candidates.sort(key=lambda child: (child.name.casefold(), child.name))
        else:
            candidates = [path]
        for candidate in candidates:
            if not path.is_dir():
                source_stat(candidate)
            key = candidate.resolve()
            if key in seen:
                continue
            seen.add(key)
            files.append(candidate)
    if not files:
        raise StorageError("SOURCE_NOT_FOUND", "No input files")
    return files


def collection_names(files):
    """Allocate consistent names for both metadata previews and staged copies."""
    reserved = {path.name.casefold() for path in files}
    used = set()
    result = []
    for path in files:
        name = path.name
        if name.casefold() in used:
            number = 2
            while True:
                name = f"{path.stem}_{number}{path.suffix}"
                if name.casefold() not in used and name.casefold() not in reserved:
                    break
                number += 1
        used.add(name.casefold())
        result.append(name)
    return result


def aggregate(entries, directory, checkpoint=lambda: None, progress=lambda _done, _total: None, *, snapshots=None,
              results_root=None):
    """Copy inputs into a leased temporary directory; caller owns the returned lease."""
    omitted = set()
    if results_root is not None:
        for entry in entries:
            folder = Path(entry)
            omitted.update(folder / name for name in omitted_members(folder, results_root))
    files = collect_files(entries, checkpoint, omitted=omitted) if snapshots is None else entries
    names = collection_names(files)
    if omitted:
        # Assign suffixes before removing holes so a saved name cannot select a different source.
        pairs = list(zip(files, names, strict=True))
        reserved = [name for path, name in pairs if path in omitted]
        write_json_atomically(Path(directory) / "omitted.json", {"names": reserved})
        files = [path for path, _ in pairs if path not in omitted]
        names = [name for path, name in pairs if path not in omitted]
    if snapshots is None:
        snapshots = [fingerprint(source_stat(path)) for path in files]
    directory = checked_path(directory)
    choose_space(directory, sum(info[0] for info in snapshots), stage="aggregate_inputs")
    lease = TemporaryDirectory(prefix="astrophoto-aggregate-", dir=directory)
    try:
        root = Path(lease.name)
        mapping = []
        for index, (source, expected, name) in enumerate(zip(files, snapshots, names, strict=True)):
            checkpoint()
            target = root / name
            stage_copy(source, target, expected, checkpoint)
            mapping.append((str(source), str(target)))
            progress(index + 1, len(files))
        for source, expected in zip(files, snapshots, strict=True):
            if fingerprint(source_stat(source)) != expected:
                raise StorageError("SOURCE_CHANGED")
        return lease, mapping
    except BaseException:
        try:
            lease.cleanup()
        except Exception:
            logger.exception("Could not clean up failed aggregation directory")
        raise
