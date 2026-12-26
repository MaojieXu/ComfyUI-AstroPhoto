"""Pick one file or folder in the local Windows desktop session."""

import sys
from threading import Lock
from typing import Literal

_source_dialog_lock = Lock()


def select_host_source_path(
    dialog_source_kind: Literal["file", "folder", "files"],
    dialog_window_title: str,
) -> dict[str, str | tuple[str, ...] | None]:
    """Select one local file or folder in the Windows desktop session.

    Args:
        dialog_source_kind: Whether to pick a file or a folder.
        dialog_window_title: Localized title shown in the native dialog.

    Returns:
        Selection status and optional selected filesystem path.
    """
    if sys.platform != "win32":
        return {"status": "unavailable", "path": None}
    if not _source_dialog_lock.acquire(blocking=False):
        return {"status": "busy", "path": None}
    try:
        try:
            import tkinter
            from tkinter import filedialog
        except (ImportError, OSError, RuntimeError):
            return {"status": "unavailable", "path": None}
        try:
            dialog_root_window = tkinter.Tk()
            try:
                dialog_root_window.withdraw()
                dialog_root_window.attributes("-topmost", True)
                if dialog_source_kind == "folder":
                    selected_source_path = filedialog.askdirectory(
                        parent=dialog_root_window,
                        title=dialog_window_title,
                        mustexist=True,
                    )
                elif dialog_source_kind == "files":
                    selected_source_path = filedialog.askopenfilenames(parent=dialog_root_window, title=dialog_window_title)
                else:
                    selected_source_path = filedialog.askopenfilename(
                        parent=dialog_root_window,
                        title=dialog_window_title,
                    )
            finally:
                dialog_root_window.destroy()
        except (OSError, RuntimeError, tkinter.TclError):
            return {"status": "unavailable", "path": None}
        if selected_source_path:
            return {"status": "selected", "path": selected_source_path}
        return {"status": "cancelled", "path": None}
    finally:
        _source_dialog_lock.release()
