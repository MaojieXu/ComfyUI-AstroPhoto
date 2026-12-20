"""Equipment and group deletion."""

from fastmcp import Context
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ....core.errors import StorageError, WriteUnconfirmed
from ...protocol.binding import require_library
from ...protocol.confirmations import confirm, preview
from ...protocol.errors import confirmation_required, user_confirmation_required
from ...protocol.naming import key
from . import failure, unexpected_output


async def deletion_impact(ctx: Context, services, *, kind, name):
    require_library(services)
    try:
        item = await services.equipment.resolve(kind, name)
        if key(item["name"]) != key(name):
            raise unexpected_output("deletion target name")
        impact = await services.equipment.impact(kind, item["id"])
    except StorageError as exc:
        raise failure(exc, kind, "impact") from exc
    except ValidationError as exc:
        raise unexpected_output("deletion impact") from exc
    subject = impact["target"]
    if (subject.get("id") != item["id"] or not isinstance(subject.get("name"), str)
            or key(subject["name"]) != key(name)):
        raise unexpected_output("deletion target")
    token = impact["token"]
    code = await preview(ctx, 'equipment-deletion',
                         {'kind': kind, 'name': key(name), 'id': item["id"]}, token=token)
    return {'target': subject, 'references': impact['references'], 'confirmation': code}


async def delete_confirmed(ctx: Context, services, *, kind, name, confirmation, confirmed):
    require_library(services)
    if not confirmation:
        raise confirmation_required('inspect deletion impact first')
    if not confirmed:
        raise user_confirmation_required()
    record = await confirm(ctx, 'equipment-deletion', 'inspect deletion impact', confirmation, confirmed,
                           {'kind': kind, 'name': key(name)},
                           expired_action='inspect impact and obtain approval')
    try:
        await services.equipment.delete(kind, record['id'], record['token'])
    except WriteUnconfirmed as exc:
        try:
            receipt = await services.equipment.impact(kind, record['id'])
            observation = ('the original target still exists' if receipt['target']['id'] == record['id']
                           else 'the original target could not be verified')
        except StorageError as check:
            observation = ('the original target no longer exists'
                           if check.code == ('TRAIN_NOT_FOUND' if kind == 'train' else 'EQUIPMENT_NOT_FOUND')
                           else 'the original target could not be verified')
        except Exception:
            # A failed observation cannot replace the original uncertain outcome.
            observation = 'the original target could not be verified'
        raise ToolError(f'DELETION_UNCONFIRMED: {observation}; inspect the original target before retrying') from exc
    except StorageError as exc:
        raise failure(exc, kind, "delete") from exc
    return {'name': name, 'deleted': True}
