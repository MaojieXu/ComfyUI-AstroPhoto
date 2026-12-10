"""Equipment records: listing, reads, and edits."""


from ...api import status
from ...api.equipment.client import listing, resolve
from ...api.equipment.views import device_view, page_view
from ...protocol.pagination import load_page, page_arguments, save_page


async def list_equipment(client, ctx, *, query, equipment_type, sort_by, continue_with, limit):
    target = await status.target_binding(client)
    args, continue_with = page_arguments(
        {'query': query, 'equipment_type': equipment_type,
         'sort_by': sort_by, 'limit': limit, 'continue_with': continue_with},
        {'query': '', 'equipment_type': None, 'sort_by': 'name_asc', 'limit': 50})
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'equipment_list', target, {})
    result = page_view(await listing(client, 'equipment', args['query'], args['sort_by'],
                                     cursor, args['limit'], args['equipment_type'], expected_instance=target[1]),
                       'equipment')
    return await save_page(ctx, 'equipment_list', target, {}, args, result)


async def get_equipment(client, *, name):
    target = await status.target_binding(client)
    return device_view(await resolve(client, 'equipment', name,
                                     expected_instance=target[1]))


async def create_equipment(client, *, equipment_type, name, product_name, notes, technical_fields):
    return device_view(await client.request('POST', 'equipment', 'equipment', body={
        'equipment_type': equipment_type, 'name': name, 'product_name': product_name, 'notes': notes,
        **(technical_fields.model_dump(exclude_unset=True) if technical_fields else {})}))
