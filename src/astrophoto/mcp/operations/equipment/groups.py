"""Equipment groups and their members."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ....core.errors import StorageError, WriteUnconfirmed
from ...api.equipment.views import page_view, train_view
from ...protocol.binding import target_binding
from ...protocol.naming import key
from ...protocol.pagination import load_page, page_arguments, save_page
from . import failure, unconfirmed_create, unexpected_output

WIRE_FIELDS = {"camera": "camera_name", "primary_optics": "primary_optics_name",
               "accessory": "accessory_name", "filters": "filter_names", "other": "other_names"}


def member_fields(values):
    """Rename group member inputs to the wire names the service accepts."""
    return {WIRE_FIELDS[name]: value for name, value in values.items()}


async def list_groups(services, ctx, *, query, sort_by, continue_with, limit):
    target = await target_binding(services)
    args, continue_with = page_arguments(
        {'query': query, 'sort_by': sort_by, 'limit': limit,
         'continue_with': continue_with},
        {'query': '', 'sort_by': 'name_asc', 'limit': 50})
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'equipment_group_list', target, {})
    try:
        page = await services.equipment.page(target[1], "train", {
            'q': args['query'], 'sort': args['sort_by'], 'limit': args['limit'], 'after': cursor})
    except StorageError as exc:
        raise failure(exc, "train", "list") from exc
    except ValidationError as exc:
        raise unexpected_output("equipment group page") from exc
    return await save_page(ctx, 'equipment_group_list', target, {}, args, page_view(page, 'train'))


async def get_group(services, *, name):
    target = await target_binding(services)
    try:
        item = await services.equipment.resolve(target[1], "train", name)
    except StorageError as exc:
        raise failure(exc, "train", "resolve") from exc
    except ValidationError as exc:
        raise unexpected_output("equipment group") from exc
    if key(item["name"]) != key(name):
        raise ToolError("INVALID_RESPONSE: equipment group resolve returned a different name")
    return train_view(item)


async def create_group(services, *, name, notes, camera, primary_optics, accessory, filters, other):
    values = {'camera': camera, 'primary_optics': primary_optics, 'accessory': accessory,
              'filters': filters, 'other': other}
    target = await target_binding(services)
    body = {'name': name, 'notes': notes, **member_fields(values)}
    try:
        item = await services.equipment.create(target[1], "train", body)
    except WriteUnconfirmed as exc:
        raise unconfirmed_create("train", name, "equipment_group_get") from exc
    except StorageError as exc:
        raise failure(exc, "train", "create") from exc
    except ValidationError as exc:
        raise unconfirmed_create("train", name, "equipment_group_get") from exc
    try:
        return train_view(item)
    except Exception as exc:
        raise unconfirmed_create("train", name, "equipment_group_get") from exc
