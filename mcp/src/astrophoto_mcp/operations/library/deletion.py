"""Deletion previews, confirmation, and batch removal."""

from fastmcp import Context
from fastmcp.exceptions import ToolError

from ...api.errors import canonical_id
from ...protocol.confirmations import confirm, preview
from ...protocol.naming import key
from ...protocol.payloads import compact
from .assets import batch_request, deletion_binding


def batch_deletion_targets(rows, *, subframes):
    items = []
    for row in rows:
        if row['status'] != 'succeeded':
            continue
        revision = row['result'].get('impact_revision')
        kind = row.get('kind')
        if (not isinstance(revision, str) or not revision
                or (kind != 'subframe_collection' if subframes else kind not in ('subframe_collection', 'video', 'image_result'))):
            raise ToolError('INVALID_RESPONSE: invalid ' + ('subframe deletion impact' if subframes else 'deletion impact'))
        try:
            canonical_id(row.get('id'))
            if subframes:
                canonical_id(row.get('member_id'))
        except ToolError:
            raise ToolError('INVALID_RESPONSE: invalid ' + ('subframe deletion target' if subframes else 'deletion target')) from None
        item = {'kind': kind, 'id': row['id'], 'impact_revision': revision}
        if subframes:
            item['member_id'] = row['member_id']
        items.append(item)
    if subframes and len({item['member_id'] for item in items}) != len(items):
        raise ToolError('INVALID_ARGUMENT: multiple selections identify the same subframe')
    return items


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


async def batch_remove_subframes(ctx: Context, client, *, collection_name, files, selector, confirmation, confirmed):
    if len(set(files)) != len(files):
        raise ToolError('INVALID_ARGUMENT: repeated file selection')
    api = client.api
    target = await deletion_binding(api)
    selection = {'collection_name': collection_name, 'files': files, 'selector': selector}
    record = await confirm(ctx, 'batch-subframes', 'preview deletion effects', confirmation, confirmed, target,
                           {'selection': selection}, expired_action='preview deletion')
    if record is None:
        rows = await batch_request(api, 'batch-deletion-impact',
                                   [{'name': collection_name, selector: value} for value in files], target)
        items = batch_deletion_targets(rows, subframes=True)
        code = await preview(ctx, 'batch-subframes', target, {'selection': selection}, items=items, preview=rows)
        return {'status': 'preview', 'items': [{**row, selector: value} for row, value in zip(rows, files, strict=True)],
                'confirmation': code}
    results = await batch_request(api, 'batch-delete', record['items'], target) if record['items'] else []
    by_member = {row['member_id']: row for row in results}
    rows = []
    for preview_row, value in zip(record['preview'], files, strict=True):
        row = by_member[preview_row['member_id']] if preview_row['status'] == 'succeeded' else preview_row
        rows.append({**row, 'name': collection_name, selector: value})
    return {'status': 'submitted', 'items': rows}


async def batch_remove(ctx: Context, client, *, names, confirmation, confirmed):
    if len({key(name) for name in names}) != len(names):
        raise ToolError('INVALID_ARGUMENT: repeated asset name')
    api = client.api
    target = await deletion_binding(api)
    record = await confirm(ctx, 'batch-deletion', 'preview deletion effects', confirmation, confirmed, target,
                           {'names': names}, expired_action='preview deletion')
    if record is None:
        rows = await batch_request(api, 'batch-deletion-impact', [{'name': name} for name in names], target)
        items = batch_deletion_targets(rows, subframes=False)
        code = await preview(ctx, 'batch-deletion', target, {'names': names}, items=items,
                             resolved_names={row['id']: row['name'] for row in rows if row['status'] == 'succeeded'},
                             failed=[row for row in rows if row['status'] == 'failed'])
        return {'status': 'preview', 'items': rows, 'confirmation': code}
    if not record['items']:
        return {'status': 'submitted', 'items': record['failed']}
    rows = await batch_request(api, 'batch-delete', record['items'], target)
    for row in rows:
        row['name'] = record['resolved_names'][row['id']]
    return {'status': 'submitted', 'items': rows + record['failed']}
