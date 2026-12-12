"""Publish new native workflow files within the host workflow root."""

import logging
import os
import tempfile

from ..core.errors import StorageError
from ..storage.paths import checked_path

logger = logging.getLogger(__name__)


def workflow_path(runtime, value, *, folder=False):
    if (not isinstance(value, str) or not value or len(value) > 240
            or (not folder and not value.endswith(".json"))
            or any(not part or part.startswith(".") or any(char in part for char in "%:\\") for part in value.split("/"))):
        raise StorageError("INVALID_WORKFLOW_PATH")
    root = getattr(runtime, "workflow_root", None)
    if root is None:
        raise StorageError("WORKFLOW_LIBRARY_UNAVAILABLE")
    try:
        target = checked_path(root / value)
        if not target.is_relative_to(root):
            raise StorageError("INVALID_WORKFLOW_PATH")
        return target
    except StorageError as exc:
        raise StorageError("INVALID_WORKFLOW_PATH") from exc


def create_workflow_file(runtime, path, content):
    """Publish a complete file atomically without replacing any existing name."""
    target = workflow_path(runtime, path)
    checked_path(target.parent).mkdir(parents=True, exist_ok=True)
    checked_path(target.parent)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".astrophoto-", delete=False) as stream:
            temporary = stream.name
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, target)
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                logger.warning("Could not remove temporary workflow file %s", temporary, exc_info=True)
