"""Reuse linear FITS files owned by a node's preview directory."""

from collections.abc import Callable
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import shutil

from ...assets.fits import FitsInfo, inspect_fits, preview_dimensions
from ...core.errors import FailureEvidence, StorageError
from ...storage.manager import fingerprint, source_stat, stage_copy
from ...storage.node_results import NodeResults
from ...storage.paths import safe_join_workspace
from .frames import write_linear_fits

PREVIEW_FILES_PER_PORT = 8


@dataclass(frozen=True, slots=True)
class PreviewFrame:
    path: Path
    info: FitsInfo


def entry_name(source: Path) -> str:
    """Name one cached file after its resolved path, so a port can hold several."""
    return hashlib.sha1(str(source).encode("utf-8")).hexdigest()[:12]


def input_frame(
    node: NodeResults, port: str, source: Path, factor: int, checkpoint: Callable[[], None],
) -> PreviewFrame:
    """Copy an upstream preview, or prepare a reduced original, once per file and revision."""
    entry = f"input/{port}/{entry_name(source)}"
    target = safe_join_workspace(node.root, f"preview/{entry}/image.fit")
    identity = (node.scope, entry)
    source_key = (source, tuple(fingerprint(source_stat(source))), factor)
    cached = node.store.preview_entries.get(identity)
    if cached is not None and cached[0] == source_key and current_file(cached[1]):
        with node.store.lock:
            if node.store.preview_entries.get(identity) is cached:
                node.store.preview_entries.pop(identity)
                node.store.preview_entries[identity] = cached
        return cached[1]

    info, _ = inspect_fits(source)
    if source_key[1] != info.revision:
        raise StorageError("SOURCE_CHANGED",
                           diagnostic=FailureEvidence("prepare_preview_cache", "source_changed"))
    size = preview_dimensions(info.width, info.height, 0, resize_factor=factor)
    copy = size == (info.width, info.height)
    with node.store.budget(info.revision[0] if copy else size[0] * size[1] * info.channels * 4 + 65536):
        pass
    with node.prepare() as temp:
        staging = Path(temp) / "image.fit"
        if copy:
            stage_copy(source, staging, list(info.revision), checkpoint)
        else:
            write_linear_fits(source, staging, size, info, checkpoint)
        prepared_info, _ = inspect_fits(staging)
        staged_bytes = source_stat(staging).st_size
        checkpoint()
        with node.store.lock, node.store.budget(0):
            node.store.check_active(node.scope)
            target.parent.mkdir(parents=True, exist_ok=True)
            staging.replace(target)
            write_meta(target.parent, source, factor, staged_bytes)
            # A rename changes the NTFS change time, so publish the new fingerprint without re-reading the file.
            published = source_stat(target)
            if published.st_size != staged_bytes:
                raise StorageError("SOURCE_CHANGED",
                                   diagnostic=FailureEvidence("publish_preview", "write_failed"))
            published_info = replace(prepared_info, revision=tuple(fingerprint(published)))
            result = PreviewFrame(target, published_info)
            node.store.preview_entries[identity] = (source_key, result)
            evict(node, port)
    return result


def forget(node: NodeResults, port: str, source: Path) -> None:
    """Drop one file's index entry so the next request rebuilds the cached linear file."""
    node.store.preview_entries.pop((node.scope, f"input/{port}/{entry_name(source)}"), None)


def current_file(frame: PreviewFrame) -> bool:
    try:
        return tuple(fingerprint(source_stat(frame.path))) == frame.info.revision
    except StorageError as error:
        if error.code == "SOURCE_NOT_FOUND":
            return False
        raise


def write_meta(directory: Path, source: Path, factor: int, size: int) -> None:
    """Describe the cached entry next to it, so the layout stays readable on disk."""
    meta = directory / "meta.json"
    temporary = directory / "meta.tmp"
    temporary.write_text(json.dumps({"source": str(source), "factor": factor, "bytes": size}, ensure_ascii=False),
                         encoding="utf-8")
    temporary.replace(meta)


def evict(node: NodeResults, port: str) -> None:
    """Keep the most recently viewed files of one port; drop the oldest entries."""
    entries = node.store.preview_entries
    prefix = f"input/{port}/"
    owned = [key for key in entries if key[0] == node.scope and key[1].startswith(prefix)]
    for key in owned[:-PREVIEW_FILES_PER_PORT]:
        _, frame = entries.pop(key)
        shutil.rmtree(frame.path.parent, ignore_errors=True)
