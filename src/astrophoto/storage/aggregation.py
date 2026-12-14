"""Prepare immutable-source file sets for a downstream directory consumer."""

import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from ..core.errors import StorageError
from .manager import choose_space, fingerprint, source_stat, stage_copy
from .paths import checked_path

logger = logging.getLogger(__name__)


def collect_files(entries, checkpoint=lambda: None):
    """Expand directories one level only, keeping input order and dropping repeats."""
    files = []
    seen = set()
    for value in entries:
        checkpoint()
        path = checked_path(value)
        candidates = (sorted((child for child in path.iterdir() if child.is_file()),
                             key=lambda child: (child.name.casefold(), child.name))
                      if path.is_dir() else [path])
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


def aggregate(entries, directory, checkpoint=lambda: None, progress=lambda _done, _total: None, *, snapshots=None):
    """Copy inputs into a leased temporary directory; caller owns the returned lease."""
    files = collect_files(entries, checkpoint) if snapshots is None else entries
    if snapshots is None:
        snapshots = [fingerprint(source_stat(path)) for path in files]
    directory = checked_path(directory)
    choose_space(directory, sum(info[0] for info in snapshots), stage="aggregate_inputs")
    lease = TemporaryDirectory(prefix="astrophoto-aggregate-", dir=directory)
    try:
        root = Path(lease.name)
        mapping = []
        for index, (source, expected, name) in enumerate(zip(files, snapshots, collection_names(files), strict=True)):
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
