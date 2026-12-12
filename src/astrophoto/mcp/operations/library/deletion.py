"""Deletion previews, confirmation, and removal."""

from fastmcp import Context
from fastmcp.exceptions import ToolError

from ...api.errors import canonical_id
from ...protocol.confirmations import confirm, preview

from ...protocol.payloads import compact
from .assets import deletion_binding


async def deletion_impact(ctx: Context, client, *, name, file_path, file_name):
    if file_path is not None and file_name is not None:
        raise ToolError('INVALID_ARGUMENT: provide at most one file selector')
    api = client.api
    target = await deletion_binding(api)
    selection = compact(name=name, file_path=file_path, file_name=file_name)
    impact = await client.named_request('POST', 'named/deletion-impact', body=selection, expected_instance=target[-1])
    revision = impact.get('impact_revision')
    if not isinstance(revision, str) or not revision:
        raise ToolError('INVALID_RESPONSE: invalid deletion impact')
    try:
        canonical_id(impact.get('id'))
        if impact.get('member_id') is not None:
            canonical_id(impact['member_id'])
    except ToolError:
        raise ToolError('INVALID_RESPONSE: invalid deletion target') from None
    if (file_path is not None or file_name is not None) != (impact.get('member_id') is not None):
        raise ToolError('INVALID_RESPONSE: deletion impact identifies a different target')
    if target != await deletion_binding(api):
        raise ToolError('INSTANCE_CHANGED: inspect deletion impact again')
    code = await preview(ctx, 'deletion', target, {}, selection=selection, asset=impact['id'],
                         member=impact.get('member_id'), revision=revision)
    public = {key: value for key, value in impact.items() if key != 'impact_revision'}
    return {**public, 'confirmation': code}


async def named_delete(ctx: Context, client, *, name, file_path, file_name, confirmation, confirmed):
    if file_path is not None and file_name is not None:
        raise ToolError('INVALID_ARGUMENT: provide at most one file selector')
    api = client.api
    target = await deletion_binding(api)
    selection = compact(name=name, file_path=file_path, file_name=file_name)
    record = await confirm(ctx, 'deletion', 'inspect deletion impact', confirmation, confirmed, target,
                           {'selection': selection}, expired_action='inspect impact')
    body = dict(selection)
    if record is not None:
        body.update(expected_id=record['asset'], expected_member_id=record['member'],
                    impact_revision=record['revision'])
    return await client.named_request('POST', 'named/delete', body=body, expected_instance=target[-1])


async def remove(ctx: Context, client, *, name, confirmation, confirmed):
    result = await named_delete(ctx, client, name=name, file_path=None, file_name=None,
                                confirmation=confirmation, confirmed=confirmed)
    return {**result, 'name': name, 'removed': result['deleted']}


async def remove_subframe(ctx: Context, client, *, collection_name, file_path, file_name, confirmation, confirmed):
    if bool(file_path) == bool(file_name):
        raise ToolError('INVALID_ARGUMENT: provide exactly one file selector')
    result = await named_delete(ctx, client, name=collection_name, file_path=file_path, file_name=file_name,
                                confirmation=confirmation, confirmed=confirmed)
    return {**result, 'collection_name': collection_name, 'removed': result['deleted']}
