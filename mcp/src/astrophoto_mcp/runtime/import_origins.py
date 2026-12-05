"""Keep import receipts bound to the storage that accepted the operation."""

import asyncio
import sqlite3
from contextlib import closing
from contextvars import ContextVar
from pathlib import Path

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware

from ..clients.status import inspect_host


_active_origin = ContextVar('astrophoto_import_origin', default=None)
_resolved_operation = ContextVar('astrophoto_import_operation', default=None)


def resolved_operation(task):
    return _resolved_operation.get() or task


async def prepare_operation(operation_id, expected_instance=None):
    binding = _active_origin.get()
    if binding is not None:
        root, identity = binding
        if expected_instance != identity:
            raise ToolError('TARGET_INSTANCE_MISMATCH: storage changed before import submission')
        task = 'IMP-' + operation_id.replace('-', '')[:8].upper()
        await asyncio.to_thread(ImportOrigins.record_operation, root, operation_id, task, identity)


class ImportOrigins(Middleware):
    def __init__(self, url, transport, http):
        self.url, self.transport, self.http = url, transport, http

    async def binding(self):
        _, status = await inspect_host(self.url, self.transport, session=self.http)
        if status is None or not status.has_library:
            raise ToolError('STORAGE_UNAVAILABLE: open the AstroPhoto panel to check the library')
        return Path(status.data_home), status.storage_instance_id

    @staticmethod
    def query(root, task):
        path = root / 'runtime' / 'mcp' / 'tasks.sqlite3'
        try:
            if not path.exists():
                return None
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS tasks (task TEXT PRIMARY KEY, identity TEXT NOT NULL, operation TEXT NOT NULL)')
                return db.execute('SELECT identity, operation FROM tasks WHERE task = ?', (task,)).fetchone()
        except (OSError, sqlite3.Error) as exc:
            raise ToolError('TASK_ORIGIN_STORAGE_ERROR: task history is unavailable; query the original host before retrying') from exc

    @staticmethod
    def record_operation(root, operation_id, task, identity):
        path = root / 'runtime' / 'mcp' / 'tasks.sqlite3'
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS tasks (task TEXT PRIMARY KEY, identity TEXT NOT NULL, operation TEXT NOT NULL)')
                db.executemany('INSERT INTO tasks VALUES (?, ?, ?)',
                               [(operation_id, identity, operation_id), (task, identity, operation_id)])
        except (OSError, sqlite3.Error) as exc:
            raise ToolError('TASK_ORIGIN_STORAGE_ERROR: import was not submitted; task history is unavailable') from exc

    async def on_call_tool(self, context, call_next):
        name = context.message.name
        if name not in {'library_import', 'library_add_subframes', 'library_import_status'}:
            return await call_next(context)
        root, identity = await self.binding()
        if name == 'library_import_status':
            task = (context.message.arguments or {}).get('task')
            original = await asyncio.to_thread(self.query, root, task)
            if original is None:
                raise ToolError('TASK_ORIGIN_UNKNOWN: query the original storage before retrying')
            if original[0] != identity:
                raise ToolError('TASK_ORIGIN_UNAVAILABLE: the original storage is unavailable')
            token = _resolved_operation.set(original[1])
            try:
                return await call_next(context)
            finally:
                _resolved_operation.reset(token)
        token = _active_origin.set((root, identity))
        try:
            return await call_next(context)
        finally:
            _active_origin.reset(token)
