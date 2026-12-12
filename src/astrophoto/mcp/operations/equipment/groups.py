"""Equipment groups and their members."""


from ...api import status
from ...api.equipment.client import listing, member_fields, resolve
from ...api.equipment.views import page_view, train_view
from ...protocol.pagination import load_page, page_arguments, save_page


async def list_groups(client, ctx, *, query, sort_by, continue_with, limit):
    target = await status.target_binding(client)
    args, continue_with = page_arguments(
        {'query': query, 'sort_by': sort_by, 'limit': limit,
         'continue_with': continue_with},
        {'query': '', 'sort_by': 'name_asc', 'limit': 50})
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'equipment_group_list', target, {})
    result = page_view(await listing(client, 'train', args['query'], args['sort_by'],
                                     cursor, args['limit'], expected_instance=target[1]), 'train')
    return await save_page(ctx, 'equipment_group_list', target, {}, args, result)


async def get_group(client, *, name):
    target = await status.target_binding(client)
    return train_view(await resolve(client, 'train', name, expected_instance=target[1]))


async def create_group(client, *, name, notes, camera, primary_optics, accessory, filters, other):
    values = {'camera': camera, 'primary_optics': primary_optics, 'accessory': accessory,
              'filters': filters, 'other': other}
    target = await status.target_binding(client)
    body = {'name': name, 'notes': notes, **member_fields(values)}
    return train_view(await client.request('POST', 'optical-trains', 'train', body=body,
                                           expected_instance=target[1]))
