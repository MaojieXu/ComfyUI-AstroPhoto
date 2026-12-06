"""Subframe listing and host folder inspection."""

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ...api import status
from ...api.contracts import OpaquePage
from ...api.errors import canonical_id
from ...api.library.views import subframe_path
from ...protocol.naming import key
from ...protocol.pagination import load_page, page_arguments, page_with_cursor, prepare_query, save_page
from ...protocol.payloads import compact


async def list_subframes(client, ctx, *, collection_name, limit, continue_with):
    args, continue_with = page_arguments({'limit': limit, 'continue_with': continue_with}, {'limit': 50})
    target = await status.target_binding(client.api)
    identity = {'collection_name': key(collection_name)}
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'library_list_subframes', target, identity)
    scope = ['named/subframes', {'name': collection_name}]
    page = prepare_query({}, args['limit'], cursor, scope)
    body = {'name': collection_name, **page}
    if cursor is not None:
        body['expected_collection_id'] = args['collection_id']
    raw = await client.named_request('POST', 'named/subframes', body=body, expected_instance=target[1])
    try:
        OpaquePage.model_validate(raw)
        canonical_id(raw.get('collection_id'))
    except (ToolError, ValidationError):
        raise ToolError('INVALID_RESPONSE: invalid collection identity or page') from None
    if cursor is not None and raw['collection_id'] != args['collection_id']:
        raise ToolError('INVALID_RESPONSE: subframe page identifies a different collection')
    args['collection_id'] = raw['collection_id']
    result = page_with_cursor(raw, scope)
    items = []
    for item in result['items']:
        path = subframe_path(item, raw['collection_id'])
        items.append(compact(file_name=item['file_name'], file_path=path, size_bytes=item['size_bytes']))
    result['items'] = items
    return await save_page(ctx, 'library_list_subframes', target, identity, args, result)


async def inspect_folder(client, ctx, *, folder_path, limit, continue_with):
    args, continue_with = page_arguments({'limit': limit, 'continue_with': continue_with}, {'limit': 100})
    target = await status.target_binding(client.api)
    identity = {'folder_path': folder_path}
    cursor = None
    if continue_with:
        args, cursor = await load_page(ctx, continue_with, 'library_inspect_folder', target, identity)
    result = await client.page('source-folder', {}, cursor, args['limit'], body={'path': folder_path},
                               expected_instance=target[1])
    result['folder_path'] = folder_path
    result['items'] = [{'relative_path': name} for name in result['items']]
    return await save_page(ctx, 'library_inspect_folder', target, identity, args, result)
