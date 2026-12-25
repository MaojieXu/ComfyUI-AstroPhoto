"""Release private Siril workspaces after Windows file handles drain."""

import shutil
import time
from pathlib import Path

_WINDOWS_WORKSPACE_CLEANUP_DELAYS_SECONDS = (0.01, 0.03, 0.1, 0.25, 0.5)
_WINDOWS_SHARING_VIOLATION_WINERROR = 32


def remove_workspace_directory(workspace_directory_path: Path) -> None:
    """Remove an isolated Siril workspace after transient file handles drain.

    Args:
        workspace_directory_path: Directory created for one isolated Siril operation.

    Raises:
        OSError: The directory still cannot be removed after transient Windows sharing delays.
    """
    # A helper may briefly hold the working directory or the just-saved FITS.
    for cleanup_delay_seconds in _WINDOWS_WORKSPACE_CLEANUP_DELAYS_SECONDS:
        try:
            shutil.rmtree(workspace_directory_path)
            return
        except PermissionError as workspace_cleanup_error:
            if (
                getattr(workspace_cleanup_error, "winerror", None)
                != _WINDOWS_SHARING_VIOLATION_WINERROR
            ):
                raise
            time.sleep(cleanup_delay_seconds)
    shutil.rmtree(workspace_directory_path)
