"""Observable MCP sessions; only negotiated HTTP session IDs are associated."""

from threading import RLock
from uuid import uuid4

from fastmcp import Context
from fastmcp.server.middleware import Middleware


class ConnectionRegistry:
    def __init__(self):
        self._lock = RLock()
        self._sessions = {}

    def opened(self, session_id):
        with self._lock:
            self._sessions.setdefault(session_id, {'id': str(uuid4()), 'role': None, 'state': 'unknown', 'operation': None, '_active': 0})

    def closed(self, session_id):
        with self._lock:
            self._sessions.pop(session_id, None)

    def set_role(self, session_id, role):
        with self._lock:
            item = self._sessions.get(session_id)
            if item is None:
                return False
            item['role'] = role
            return True

    def begin(self, session_id, operation):
        with self._lock:
            item = self._sessions.get(session_id)
            if item is not None:
                item['_active'] += 1
                item['state'] = 'connected'
                item['operation'] = operation if item['_active'] == 1 else None

    def end(self, session_id):
        with self._lock:
            item = self._sessions.get(session_id)
            if item is not None:
                item['_active'] -= 1
                if not item['_active']:
                    item['state'] = 'unknown'
                    item['operation'] = None

    def snapshot(self):
        with self._lock:
            return [{k: v for k, v in item.items() if k != '_active'} for item in self._sessions.values()]


def session_id(ctx: Context):
    request = ctx.request_context
    if request is None or not request.protocol_version or request.protocol_version >= '2026-07-28':
        return None
    # A server-validated negotiated session only; never attribute by address.
    if ctx.transport != 'streamable-http':
        return None
    try:
        return ctx.session_id
    except RuntimeError:
        return None


class ConnectionMiddleware(Middleware):
    def __init__(self, registry):
        self.registry = registry

    async def on_call_tool(self, context, call_next):
        ctx = context.fastmcp_context
        sid = session_id(ctx) if ctx is not None else None
        name = context.message.name
        if sid and name != 'call_tool':
            self.registry.begin(sid, name)
        try:
            return await call_next(context)
        finally:
            if sid and name != 'call_tool':
                self.registry.end(sid)


class SessionObserver:
    def __init__(self, app, registry):
        self.app = app
        self.registry = registry

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = dict(scope.get('headers', []))
        incoming = headers.get(b'mcp-session-id')

        async def observe(message):
            if message['type'] == 'http.response.start':
                status = message['status']
                outgoing = dict(message.get('headers', [])).get(b'mcp-session-id')
                if outgoing and not incoming and 200 <= status < 300:
                    self.registry.opened(outgoing.decode('ascii'))
                if incoming and scope['method'] == 'DELETE' and 200 <= status < 300:
                    self.registry.closed(incoming.decode('ascii'))
            await send(message)

        await self.app(scope, receive, observe)
