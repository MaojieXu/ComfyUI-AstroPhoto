"""Equipment groups and their members."""

from fastmcp.exceptions import ToolError

from ...api import status
from ...api.equipment.client import listing, member_fields, resolve
from ...api.equipment.views import page_view, train_view
from ...protocol.annotations import UNSET
from ...protocol.pagination import load_page, page_arguments, save_page


async def list_groups(client, ctx, *, query, archive_filter, sort_by, continue_with, limit):
    target = await status.target_binding(client)
    args, continue_with = page_arguments(
        {'query': query, 'archive_filter': archive_filter, 'sort_by': sort_by, 'limit': limit,
         'continue_with': continue_with},
        {'query': '', 'archive_filter': 'active', 'sort_by': 'name_asc', 'limit': 50})
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'optical_train_list', target, {})
    result = page_view(await listing(client, 'train', args['query'], args['archive_filter'], args['sort_by'],
                                     cursor, args['limit'], expected_instance=target[1]), 'train')
    return await save_page(ctx, 'optical_train_list', target, {}, args, result)


async def get_group(client, *, name, include_archived):
    target = await status.target_binding(client)
    return train_view(await resolve(client, 'train', name, archived=include_archived, expected_instance=target[1]))


async def create_group(client, *, name, notes, camera, primary_optics, accessory, filters, other):
    values = {'camera': camera, 'primary_optics': primary_optics, 'accessory': accessory,
              'filters': filters, 'other': other}
    target = await status.target_binding(client)
    body = {'name': name, 'notes': notes, **member_fields(values)}
    return train_view(await client.request('POST', 'optical-trains', 'train', body=body,
                                           expected_instance=target[1]))


async def update_group(client, *, name, new_name, notes, camera, primary_optics, accessory, filters, other):
    target = await status.target_binding(client)
    changes = {key: value for key, value in [('camera', camera), ('primary_optics', primary_optics),
                                             ('accessory', accessory), ('filters', filters), ('other', other)]
               if value is not UNSET}
    if new_name is UNSET and notes is UNSET and not changes:
        raise ToolError('INVALID_ARGUMENT: provide at least one field to update')
    body = {}
    if new_name is not UNSET:
        body['name'] = new_name
    if notes is not UNSET:
        body['notes'] = notes
    body.update(member_fields(changes))
    result = await client.request('POST', 'optical-trains/by-name/update', 'train_update',
                                  body={'name': name, 'changes': body}, expected_instance=target[1])
    return {**train_view(result['after']), 'changed': result['changed'], 'cleared': result['cleared']}


async def set_archived(client, *, name, archived):
    target = await status.target_binding(client)
    return train_view(await client.request('POST', 'optical-trains/by-name/archive', 'train',
                                           body={'name': name, 'archived': archived},
                                           expected_instance=target[1]))
