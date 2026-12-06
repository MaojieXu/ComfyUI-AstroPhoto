"""Equipment, group, and preset deletion state machines."""

from fastmcp import Context
from fastmcp.exceptions import ToolError

from ...api import status
from ...api.equipment.client import resolve
from ...api.errors import write_result_unconfirmed
from ...protocol.confirmations import confirm, preview
from ...protocol.errors import confirmation_required, user_confirmation_required
from ...protocol.naming import key


async def deletion_impact(ctx: Context, client, *, kind, name, preset_id=None):
    target = await status.target_binding(client)
    resource_kind = 'train' if kind == 'train' else 'equipment'
    item = await resolve(client, resource_kind, name, archived=True, expected_instance=target[1])
    base = 'optical-trains' if kind == 'train' else 'equipment'
    path = f'{base}/{item["id"]}'
    if kind == 'preset':
        path += f'/presets/{preset_id}'
    impact = await client.request('GET', path + '/deletion-impact', kind + '_impact', expected_instance=target[1])
    token = impact.pop('token')
    code = await preview(ctx, 'equipment-deletion', target,
                         {'kind': kind, 'name': key(name), 'path': path, 'preset_id': preset_id}, token=token)
    return {**impact, 'confirmation': code}


async def delete_confirmed(ctx: Context, client, *, kind, name, confirmation, confirmed, preset_id=None):
    if not confirmation:
        raise confirmation_required('inspect deletion impact first')
    if not confirmed:
        raise user_confirmation_required()
    target = await status.target_binding(client)
    record = await confirm(ctx, 'equipment-deletion', 'inspect deletion impact', confirmation, confirmed, target,
                           {'kind': kind, 'name': key(name), 'preset_id': preset_id},
                           expired_action='inspect impact and obtain approval')
    try:
        await client.request('DELETE', record['path'], kind, body={'token': record['token']},
                             expected_instance=target[1])
    except ToolError as exc:
        if not write_result_unconfirmed(exc) and not str(exc).startswith('TARGET_INSTANCE_MISMATCH:'):
            raise
        try:
            await client.request('GET', record['path'] + '/deletion-impact', kind + '_impact',
                                 expected_instance=target[1])
            observation = 'the original target still exists'
        except ToolError:
            observation = 'the original target could not be verified'
        raise ToolError(f'DELETION_UNCONFIRMED: {observation}; inspect the original target before retrying') from exc
    return {'name': name, 'deleted': True, **({'preset_id': preset_id} if preset_id else {})}
