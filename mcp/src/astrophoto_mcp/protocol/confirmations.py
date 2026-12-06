"""One preview-then-confirm state machine for every destructive MCP action."""

import secrets
import time

from fastmcp import Context

from .errors import confirmation_expired, confirmation_required, user_confirmation_required
from .session import get_state, set_state

_LIFETIME_SECONDS = 600


async def preview(ctx: Context, scope: str, target: list, identity: dict, **payload):
    """Store a short-lived handle for an inspected effect and return its code."""
    code = secrets.token_hex(16).upper()
    await set_state(ctx, f'{scope}:{code}', {'target': target, **identity, **payload,
                                             'expires': time.time() + _LIFETIME_SECONDS})
    return code


async def confirm(ctx: Context, scope: str, action: str, confirmation, confirmed, target: list,
                  identity: dict, *, expired_action: str | None = None):
    """Return the stored handle, or None while the caller still has to preview."""
    if not confirmation:
        if confirmed:
            raise confirmation_required(action + ' first')
        return None
    if not confirmed:
        raise user_confirmation_required()
    record = await get_state(ctx, f'{scope}:{confirmation}')
    if (not isinstance(record, dict) or record.get('expires', 0) < time.time()
            or record.get('target') != target
            or any(record.get(name) != value for name, value in identity.items())):
        raise confirmation_expired((expired_action or action) + ' again')
    return record
