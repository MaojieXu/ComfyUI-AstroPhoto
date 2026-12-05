"""Local index of submitted tasks and the AstroPhoto instance that accepted them."""

import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from fastmcp.exceptions import ToolError


def task_database():
    if override := os.environ.get("ASTROPHOTO_MCP_STATE_DIR"):
        return Path(override) / "tasks.sqlite3"
    root = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else os.environ.get("XDG_STATE_HOME")
    return Path(root or Path.home() / ".local/state") / "astrophoto-mcp" / "tasks.sqlite3"


class TaskOrigins:
    def __init__(self, path):
        self.path = path

    def query(self, task, origin=None):
        try:
            if origin is None and not self.path.exists():
                return []
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS tasks (task TEXT, url TEXT, identity TEXT, "
                           "PRIMARY KEY (task, identity))")
                if origin is not None:
                    db.execute("INSERT OR REPLACE INTO tasks VALUES (?, ?, ?)", (task, *origin))
                return db.execute("SELECT url, identity FROM tasks WHERE task = ?", (task,)).fetchall()
        except (OSError, sqlite3.Error) as exc:
            detail = f" Import task {task} was recorded." if origin is not None else ""
            raise ToolError(f"TASK_ORIGIN_STORAGE_ERROR: local task history is unavailable.{detail}") from exc
