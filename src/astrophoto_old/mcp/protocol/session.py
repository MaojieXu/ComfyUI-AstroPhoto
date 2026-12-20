"""Short-lived state restricted to a verified MCP connection scope."""

import time

from fastmcp.exceptions import ToolError


def _scope(ctx):
    # Legacy HTTP has stable session state. Modern HTTP uses unguessable
    # capability handles with short-lived process state instead.
    request = ctx.request_context
    if request is None or not request.protocol_version:
        raise ToolError('SESSION_SCOPE_UNAVAILABLE: no negotiated MCP session')
    if request.protocol_version < '2026-07-28':
        return 'session'
    return 'capability'


async def get_state(ctx, key):
    if _scope(ctx) == 'session':
        return await ctx.get_state(key)
    value = getattr(ctx.fastmcp, '_astrophoto_short_state', {}).get(key)
    if value and value.get('expires', 0) > time.time():
        return value
    return None


async def set_state(ctx, key, value):
    if _scope(ctx) == 'session':
        return await ctx.set_state(key, value)
    cache = getattr(ctx.fastmcp, '_astrophoto_short_state', None)
    if cache is None:
        cache = {}
        ctx.fastmcp._astrophoto_short_state = cache
    now = time.time()
    for old in [k for k, v in cache.items() if v.get('expires', 0) <= now]:
        cache.pop(old, None)
    if len(cache) >= 1024:
        raise ToolError('SESSION_STATE_FULL: retry after existing handles expire')
    cache[key] = value
