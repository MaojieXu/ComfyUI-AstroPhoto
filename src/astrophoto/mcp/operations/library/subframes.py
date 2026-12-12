"""Subframe listing and host folder inspection."""

from pydantic import ValidationError

from ....core.errors import StorageError
from ...api.library.views import subframe_path
from ...protocol.binding import target_binding
from ...protocol.naming import key
from ...protocol.pagination import load_page, page_arguments, page_with_cursor, prepare_query, save_page
from ...protocol.payloads import compact
from . import failure, unexpected_output


async def list_subframes(services, ctx, *, collection_name, limit, continue_with):
    args, continue_with = page_arguments({'limit': limit, 'continue_with': continue_with}, {'limit': 50})
    target = await target_binding(services)
    identity = {'collection_name': key(collection_name)}
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'library_list_subframes', target, identity)
    scope = ['named/subframes', {'name': collection_name}]
    body = {'name': collection_name, **prepare_query({}, args['limit'], cursor, scope)}
    if cursor is not None:
        body['expected_collection_id'] = args['collection_id']
    try:
        raw = await services.library.list_subframes(target[1], body)
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('subframe page') from exc
    if cursor is not None and raw['collection_id'] != args['collection_id']:
        raise unexpected_output('subframe page')
    args['collection_id'] = raw['collection_id']
    result = page_with_cursor(raw, scope)
    items = []
    for item in result['items']:
        path = subframe_path(item, raw['collection_id'])
        items.append(compact(file_name=item['file_name'], file_path=path, size_bytes=item['size_bytes']))
    result['items'] = items
    return await save_page(ctx, 'library_list_subframes', target, identity, args, result)


async def inspect_folder(services, ctx, *, folder_path, limit, continue_with):
    args, continue_with = page_arguments({'limit': limit, 'continue_with': continue_with}, {'limit': 100})
    target = await target_binding(services)
    identity = {'folder_path': folder_path}
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'library_inspect_folder', target, identity)
    scope = ['source-folder', {}, {'path': folder_path}]
    try:
        raw = await services.library.inspect_folder(
            target[1], {'path': folder_path}, prepare_query({}, args['limit'], cursor, scope))
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('folder page') from exc
    result = page_with_cursor(raw, scope)
    result['folder_path'] = folder_path
    result['items'] = [{'relative_path': name} for name in result['items']]
    return await save_page(ctx, 'library_inspect_folder', target, identity, args, result)
