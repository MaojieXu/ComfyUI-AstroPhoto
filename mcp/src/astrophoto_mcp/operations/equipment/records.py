"""Equipment records: listing, reads, and edits."""

from fastmcp.exceptions import ToolError

from ...api import status
from ...api.equipment.client import listing, resolve
from ...api.equipment.views import device_view, page_view
from ...protocol.annotations import UNSET
from ...protocol.pagination import load_page, page_arguments, save_page


async def list_equipment(client, ctx, *, query, equipment_type, archive_filter, sort_by, continue_with, limit):
    target = await status.target_binding(client)
    args, continue_with = page_arguments(
        {'query': query, 'equipment_type': equipment_type, 'archive_filter': archive_filter,
         'sort_by': sort_by, 'limit': limit, 'continue_with': continue_with},
        {'query': '', 'equipment_type': None, 'archive_filter': 'active', 'sort_by': 'name_asc', 'limit': 50})
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'equipment_list', target, {})
    result = page_view(await listing(client, 'equipment', args['query'], args['archive_filter'], args['sort_by'],
                                     cursor, args['limit'], args['equipment_type'], expected_instance=target[1]),
                       'equipment')
    return await save_page(ctx, 'equipment_list', target, {}, args, result)


async def get_equipment(client, *, name, include_archived):
    target = await status.target_binding(client)
    return device_view(await resolve(client, 'equipment', name, archived=include_archived,
                                     expected_instance=target[1]))


async def create_equipment(client, *, equipment_type, name, product_name, notes, technical_fields):
    return device_view(await client.request('POST', 'equipment', 'equipment', body={
        'equipment_type': equipment_type, 'name': name, 'product_name': product_name, 'notes': notes,
        **(technical_fields.model_dump(exclude_unset=True) if technical_fields else {})}))


async def update_equipment(client, *, name, new_name, product_name, notes, technical_fields):
    target = await status.target_binding(client)
    changes = {key: value for key, value in [('name', new_name), ('product_name', product_name)]
               if value is not UNSET}
    if notes is not UNSET:
        changes['notes'] = notes
    if technical_fields is not UNSET:
        changes.update(technical_fields.model_dump(exclude_unset=True))
    if not changes:
        raise ToolError('INVALID_ARGUMENT: provide at least one field to update')
    result = await client.request('POST', 'equipment/by-name/update', 'equipment_update',
                                  body={'name': name, 'changes': changes}, expected_instance=target[1])
    return {**device_view(result['after']), 'changed': result['changed'], 'cleared': result['cleared']}


async def set_archived(client, *, name, archived):
    target = await status.target_binding(client)
    return device_view(await client.request('POST', 'equipment/by-name/archive', 'equipment',
                                            body={'name': name, 'archived': archived},
                                            expected_instance=target[1]))
