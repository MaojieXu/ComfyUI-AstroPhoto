"""Pick one file or folder in the local Windows desktop session."""

import sys
from threading import Lock
from typing import Literal

_dialog = Lock()


def pick_source(kind: Literal["file", "folder"], title: str) -> dict[str, str | None]:
    if sys.platform != "win32":
        return {"status": "unavailable", "path": None}
    if not _dialog.acquire(blocking=False):
        return {"status": "busy", "path": None}
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            if kind == "folder":
                path = filedialog.askdirectory(parent=root, title=title, mustexist=True)
            else:
                path = filedialog.askopenfilename(parent=root, title=title)
            return {"status": "selected", "path": path} if path else {"status": "cancelled", "path": None}
        finally:
            root.destroy()
    except (ImportError, OSError, RuntimeError):
        return {"status": "unavailable", "path": None}
    except tk.TclError:
        return {"status": "unavailable", "path": None}
    finally:
        _dialog.release()
