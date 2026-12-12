"""Deletion previews, confirmation, and removal."""

from fastmcp import Context
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ....core.errors import StorageError, WriteUnconfirmed
from ...api.errors import canonical_id
from ...protocol.binding import target_binding
from ...protocol.confirmations import confirm, preview
from ...protocol.payloads import compact
from . import failure, unexpected_output


async def deletion_impact(ctx: Context, services, *, name, file_path, file_name):
    if file_path is not None and file_name is not None:
        raise ToolError('INVALID_ARGUMENT: provide at most one file selector')
    target = await target_binding(services)
    selection = compact(name=name, file_path=file_path, file_name=file_name)
    try:
        impact = await services.library.deletion_impact(target[1], selection)
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('deletion impact') from exc
    revision = impact.get('impact_revision')
    if not isinstance(revision, str) or not revision:
        raise unexpected_output('deletion impact')
    try:
        canonical_id(impact.get('id'))
        if impact.get('member_id') is not None:
            canonical_id(impact['member_id'])
    except ToolError:
        raise unexpected_output('deletion target') from None
    if (file_path is not None or file_name is not None) != (impact.get('member_id') is not None):
        raise unexpected_output('deletion target')
    if target != await target_binding(services):
        raise ToolError('INSTANCE_CHANGED: inspect deletion impact again')
    code = await preview(ctx, 'deletion', target, {}, selection=selection, asset=impact['id'],
                         member=impact.get('member_id'), revision=revision)
    public = {key: value for key, value in impact.items() if key != 'impact_revision'}
    return {**public, 'confirmation': code}


async def named_delete(ctx: Context, services, *, name, file_path, file_name, confirmation, confirmed):
    if file_path is not None and file_name is not None:
        raise ToolError('INVALID_ARGUMENT: provide at most one file selector')
    target = await target_binding(services)
    selection = compact(name=name, file_path=file_path, file_name=file_name)
    record = await confirm(ctx, 'deletion', 'inspect deletion impact', confirmation, confirmed, target,
                           {'selection': selection}, expired_action='inspect impact')
    body = dict(selection)
    if record is not None:
        body.update(expected_id=record['asset'], expected_member_id=record['member'],
                    impact_revision=record['revision'])
    try:
        result = await services.library.delete_named(target[1], body)
    except WriteUnconfirmed as exc:
        if exc.details and ("catalog_state" in exc.details or "remaining_asset_ids" in exc.details):
            raise failure(exc) from exc
        raise deletion_unconfirmed(name, file_name, file_path) from exc
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise deletion_unconfirmed(name, file_name, file_path) from exc
    if record is not None and result.get("id") != (record["member"] or record["asset"]):
        raise deletion_unconfirmed(name, file_name, file_path)
    return result


async def remove(ctx: Context, services, *, name, confirmation, confirmed):
    result = await named_delete(ctx, services, name=name, file_path=None, file_name=None,
                                confirmation=confirmation, confirmed=confirmed)
    return {**result, 'name': name, 'removed': result['deleted']}


async def remove_subframe(ctx: Context, services, *, collection_name, file_path, file_name, confirmation, confirmed):
    if bool(file_path) == bool(file_name):
        raise ToolError('INVALID_ARGUMENT: provide exactly one file selector')
    result = await named_delete(ctx, services, name=collection_name, file_path=file_path, file_name=file_name,
                                confirmation=confirmation, confirmed=confirmed)
    return {**result, 'collection_name': collection_name, 'removed': result['deleted']}


def deletion_unconfirmed(name, file_name, file_path=None):
    """Return the tool error for a deletion whose catalogue commit could not be confirmed."""
    if file_name is not None or file_path is not None:
        target = f"{name}/{file_name}" if file_name else f"a selected subframe in {name}"
        check = f"library_list_subframes(collection_name={name!r})"
    else:
        target = name
        check = f"library_get(name={name!r})"
    return ToolError(f'DELETION_UNCONFIRMED: the outcome for {target} is unknown; '
                     f'inspect the original target with {check} before retrying')
