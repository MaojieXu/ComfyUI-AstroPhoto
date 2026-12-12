"""Short-lived, session-scoped handles for paginated business tools."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from hashlib import sha256
from json import dumps, loads
import secrets
import time

from fastmcp import Context
from fastmcp.exceptions import ToolError

from .annotations import UNSET
from .session import get_state, set_state

_LIFETIME_SECONDS = 600


def page_arguments(supplied: dict, defaults: dict):
    """Refuse filters with a handle and apply the listing defaults."""
    continue_with = supplied.pop('continue_with')
    if continue_with and any(value is not UNSET for value in supplied.values()):
        raise ToolError('CONTINUATION_MISMATCH: do not provide filters with continue_with')
    return {name: defaults[name] if value is UNSET else value for name, value in supplied.items()}, continue_with


async def load_page(ctx: Context, handle: str, tool: str, target: list, identity: dict):
    """Recover a page request, refusing mismatched or expired handles."""
    record = await get_state(ctx, 'pagination:' + handle)
    if (not isinstance(record, dict) or record.get('expires', 0) <= time.time()
            or record.get('tool') != tool or record.get('target') != target
            or record.get('identity') != identity):
        raise ToolError('CONTINUATION_EXPIRED: rerun the original search')
    return record['arguments'], record['cursor']


async def save_page(ctx: Context, tool: str, target: list, identity: dict, arguments: dict, result: dict):
    """Replace an opaque backend cursor with an independent short handle."""
    cursor = result.pop('next_cursor')
    result['returned'] = len(result['items'])
    result['has_more'] = cursor is not None
    result['continue_with'] = None
    if cursor:
        handle = secrets.token_hex(16).upper()
        try:
            await set_state(ctx, 'pagination:' + handle, {
                'expires': time.time() + _LIFETIME_SECONDS, 'tool': tool, 'target': target,
                'identity': identity, 'arguments': arguments, 'cursor': cursor,
            })
        except ToolError as exc:
            if not str(exc).startswith('SESSION_SCOPE_UNAVAILABLE:'):
                raise
            result['continuation_unavailable'] = True
        else:
            result['continue_with'] = handle
    return result


def fingerprint(value):
    return sha256(dumps(value, sort_keys=True).encode()).hexdigest()


def cursor_token(position, scope):
    return urlsafe_b64encode(dumps([position, fingerprint(scope)]).encode()).decode()


def cursor_position(cursor, scope):
    try:
        position, digest = loads(urlsafe_b64decode(cursor).decode())
    except (ValueError, TypeError, RecursionError) as exc:
        raise ToolError("INVALID_CURSOR: reuse the cursor with the same listing and filters") from exc
    if digest != fingerprint(scope) or not isinstance(position, str) or not position:
        raise ToolError("INVALID_CURSOR: reuse the cursor with the same listing and filters")
    return position


def prepare_query(params, limit, cursor, scope):
    query = {**params, "limit": str(limit)}
    if cursor is not None:
        query["after"] = cursor_position(cursor, scope)
    return query


def page_with_cursor(response, scope):
    if response.get("next") == "":
        raise ToolError("INVALID_RESPONSE: empty continuation cursor")
    result = {key: value for key, value in response.items() if key != "next"}
    result["next_cursor"] = cursor_token(response["next"], scope) if response["next"] else None
    return result
