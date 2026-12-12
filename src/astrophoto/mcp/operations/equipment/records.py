"""Equipment records: listing, reads, and edits."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ....core.errors import StorageError, WriteUnconfirmed
from ...api.equipment.views import device_view, page_view
from ...protocol.binding import target_binding
from ...protocol.naming import key
from ...protocol.pagination import load_page, page_arguments, save_page
from . import failure, unconfirmed_create, unexpected_output


async def list_equipment(services, ctx, *, query, equipment_type, sort_by, continue_with, limit):
    target = await target_binding(services)
    args, continue_with = page_arguments(
        {'query': query, 'equipment_type': equipment_type,
         'sort_by': sort_by, 'limit': limit, 'continue_with': continue_with},
        {'query': '', 'equipment_type': None, 'sort_by': 'name_asc', 'limit': 50})
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'equipment_list', target, {})
    try:
        page = await services.equipment.page(target[1], "equipment", {
            'q': args['query'], 'sort': args['sort_by'], 'limit': args['limit'],
            'after': cursor, 'type': args['equipment_type']})
    except StorageError as exc:
        raise failure(exc, "equipment", "list") from exc
    except ValidationError as exc:
        raise unexpected_output("equipment page") from exc
    return await save_page(ctx, 'equipment_list', target, {}, args, page_view(page, 'equipment'))


async def get_equipment(services, *, name):
    """Read one device by name from the business service this host shares with MCP."""
    target = await target_binding(services)
    try:
        item = await services.equipment.resolve(target[1], "equipment", name)
    except StorageError as exc:
        raise failure(exc, "equipment", "resolve") from exc
    except ValidationError as exc:
        raise unexpected_output("equipment record") from exc
    if key(item["name"]) != key(name):
        raise ToolError("INVALID_RESPONSE: equipment resolve returned a different name")
    return device_view(item)


async def create_equipment(services, *, equipment_type, name, product_name, notes, technical_fields):
    target = await target_binding(services)
    body = {'equipment_type': equipment_type, 'name': name, 'product_name': product_name, 'notes': notes,
            **(technical_fields.model_dump(exclude_unset=True) if technical_fields else {})}
    try:
        item = await services.equipment.create(target[1], "equipment", body)
    except WriteUnconfirmed as exc:
        raise unconfirmed_create("equipment", name, "equipment_get") from exc
    except StorageError as exc:
        raise failure(exc, "equipment", "create") from exc
    except ValidationError as exc:
        raise unconfirmed_create("equipment", name, "equipment_get") from exc
    try:
        return device_view(item)
    except Exception as exc:
        raise unconfirmed_create("equipment", name, "equipment_get") from exc
