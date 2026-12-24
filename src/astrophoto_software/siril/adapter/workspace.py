"""Release private Siril workspaces after Windows file handles drain."""

import shutil
import time
from pathlib import Path


def remove_workspace(workdir: Path) -> None:
    # A helper may briefly hold the working directory or the just-saved FITS.
    """Clean up the workspace created for this Siril operation."""
    for delay in (0.01, 0.03, 0.1, 0.25, 0.5):
        try:
            shutil.rmtree(workdir)
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) != 32:
                raise
            time.sleep(delay)
    shutil.rmtree(workdir)
