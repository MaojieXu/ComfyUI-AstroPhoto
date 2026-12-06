"""MCP-owned index from short import tasks to the storage that accepted them."""

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

from fastmcp.exceptions import ToolError

from ..api.status import inspect_host

TASKS = Path('runtime', 'mcp', 'tasks.sqlite3')
SCHEMA = 'CREATE TABLE IF NOT EXISTS tasks (task TEXT PRIMARY KEY, identity TEXT NOT NULL, operation TEXT NOT NULL)'


def origin_file(root):
    return root / TASKS


def record_operation(root, operation_id, task, identity):
    path = origin_file(root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(SCHEMA)
            db.executemany('INSERT INTO tasks VALUES (?, ?, ?)',
                           [(operation_id, identity, operation_id), (task, identity, operation_id)])
    except (OSError, sqlite3.Error) as exc:
        raise ToolError('TASK_ORIGIN_STORAGE_ERROR: import was not submitted; task history is unavailable') from exc


def query_origin(root, task):
    path = origin_file(root)
    try:
        if not path.exists():
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(SCHEMA)
            return db.execute('SELECT identity, operation FROM tasks WHERE task = ?', (task,)).fetchone()
    except (OSError, sqlite3.Error) as exc:
        raise ToolError('TASK_ORIGIN_STORAGE_ERROR: task history is unavailable; query the original host before retrying') from exc


class TaskOrigins:
    """Bind import receipts to the storage instance that accepted the operation."""

    def __init__(self, url, transport, http):
        self.url, self.transport, self.http = url, transport, http

    async def binding(self):
        _, status = await inspect_host(self.url, self.transport, session=self.http)
        if status is None or not status.has_library:
            raise ToolError('STORAGE_UNAVAILABLE: open the AstroPhoto panel to check the library')
        return Path(status.data_home), status.storage_instance_id

    async def record(self, operation_id, expected_instance):
        root, identity = await self.binding()
        if expected_instance != identity:
            raise ToolError('TARGET_INSTANCE_MISMATCH: storage changed before import submission')
        task = 'IMP-' + operation_id.replace('-', '')[:8].upper()
        await asyncio.to_thread(record_operation, root, operation_id, task, identity)

    async def resolve(self, task):
        """Return the recorded operation for the verified instance, or no operation when this index has no record.

        The host persists short tasks in its own database, which survives a Data Root move that does not
        carry this index. A missing record therefore means the caller resolves the task from host state.
        """
        root, identity = await self.binding()
        original = await asyncio.to_thread(query_origin, root, task)
        if original is None:
            return None, identity
        if original[0] != identity:
            raise ToolError('TASK_ORIGIN_UNAVAILABLE: the original storage is unavailable')
        return original[1], identity
