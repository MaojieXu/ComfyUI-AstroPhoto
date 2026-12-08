"""Reuse linear FITS files owned by a node's preview directory."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ...assets.fits import FitsInfo, inspect_fits, preview_dimensions
from ...core.errors import StorageError
from ...storage.manager import fingerprint, source_stat, stage_copy
from ...storage.node_results import NodeResults
from ...storage.paths import safe_join_workspace
from .frames import write_linear_fits


@dataclass(frozen=True, slots=True)
class PreviewFrame:
    path: Path
    info: FitsInfo


def input_frame(
    node: NodeResults, port: str, source: Path, factor: int, checkpoint: Callable[[], None],
) -> PreviewFrame:
    """Copy an upstream preview, or prepare a reduced original, once per revision."""
    target = safe_join_workspace(node.root, f"preview/input/{port}/image.fit")
    identity = (node.scope, f"input/{port}")
    source_key = (source, tuple(fingerprint(source_stat(source))), factor)
    cached = node.store.preview_entries.get(identity)
    if cached is not None and cached[0] == source_key and current_file(cached[1]):
        return cached[1]

    info, _ = inspect_fits(source)
    if source_key[1] != info.revision:
        raise StorageError("SOURCE_CHANGED")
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
        checkpoint()
        with node.store.lock, node.store.budget(0):
            node.store.check_active(node.scope)
            target.parent.mkdir(parents=True, exist_ok=True)
            staging.replace(target)
            # Windows may assign a different ctime for a rename.
            published_info, _ = inspect_fits(target)
            if (prepared_info.width, prepared_info.height) != (published_info.width, published_info.height):
                raise StorageError("SOURCE_CHANGED")
            result = PreviewFrame(target, published_info)
            node.store.preview_entries[identity] = (source_key, result)
    return result


def current_file(frame: PreviewFrame) -> bool:
    try:
        return tuple(fingerprint(source_stat(frame.path))) == frame.info.revision
    except StorageError as error:
        if error.code == "SOURCE_NOT_FOUND":
            return False
        raise


def output_frames(node: NodeResults, key, ports: tuple[str, ...], process, checkpoint) -> dict[str, PreviewFrame]:
    """Publish one complete output set for the given input revisions and parameters."""
    identity = (node.scope, "output")
    cached = node.store.preview_entries.get(identity)
    if cached is not None and cached[0] == key and all(current_file(frame) for frame in cached[1].values()):
        return cached[1]

    with node.prepare() as temp:
        staging = Path(temp)
        paths = {port: safe_join_workspace(staging, f"preview/output/{port}/image.fit") for port in ports}
        for path in paths.values():
            path.parent.mkdir(parents=True)
        process(paths)
        for path in paths.values():
            inspect_fits(path)
        checkpoint()
        node.publish_preview_output(staging, files=tuple(paths.values()))
    result = {}
    for port, path in paths.items():
        final = node.root / path.relative_to(staging)
        info, _ = inspect_fits(final)
        result[port] = PreviewFrame(final, info)
    node.store.preview_entries[identity] = (key, result)
    return result
