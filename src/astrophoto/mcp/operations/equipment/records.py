"""Equipment records: listing, reads, and edits."""

from fastmcp.exceptions import ToolError

from ....core.errors import StorageError
from ...api import status
from ...api.equipment.client import equipment_error_code, listing, resolve
from ...api.equipment.views import device_view, page_view
from ...api.errors import safe_fields
from ...protocol.naming import key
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


async def get_equipment(client, *, name, local=None):
    """Read one device by name, preferring the bound host service when it shares this process."""
    target = await status.target_binding(client)
    if local is not None:
        try:
            item = await local(target[1], name)
        except StorageError as exc:
            fields = safe_fields(exc.details)
            code = equipment_error_code(exc.code, fields, "equipment")
            suffix = "".join(f" {field}={reason}" for field, reason in sorted(fields.items()))
            if (evidence := exc.diagnostic) is not None:
                suffix += f" stage={evidence.stage} reason_code={evidence.reason_code}"
            raise ToolError(f"{code}: Resolve equipment by name on the bound host{suffix}") from exc
        if item is not None:
            if key(item["name"]) != key(name):
                raise ToolError("INVALID_RESPONSE: equipment resolve returned a different name")
            return device_view(item)
    return device_view(await resolve(client, 'equipment', name,
                                     expected_instance=target[1]))


async def create_equipment(client, *, equipment_type, name, product_name, notes, technical_fields):
    return device_view(await client.request('POST', 'equipment', 'equipment', body={
        'equipment_type': equipment_type, 'name': name, 'product_name': product_name, 'notes': notes,
        **(technical_fields.model_dump(exclude_unset=True) if technical_fields else {})}))
