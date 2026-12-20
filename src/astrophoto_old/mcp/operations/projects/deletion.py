"""Project and logical-node deletion state machines."""

from fastmcp import Context
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ....core.errors import StorageError, WriteUnconfirmed
from ...protocol.binding import require_library
from ...protocol.confirmations import confirm, preview
from ...protocol.errors import confirmation_required, user_confirmation_required
from . import failure, unconfirmed, unexpected_output
from ...api.errors import canonical_id
from ...api.projects.views import valid_receipt_path
from .tree import project_record


async def impact(services, project, path):
    try:
        result = await services.projects.project_read({"path": path, "view": "impact"},
                                                     project_id=project['id'])
    except StorageError as exc:
        raise failure(exc) from exc
    except ValidationError as exc:
        raise unexpected_output('project deletion impact') from exc
    return {"project_name": project["name"], "path": path, **result}


async def remove(services, project, record):
    node_id = record["node_id"]
    removed_id = node_id or project["id"]
    expected_impact = record["impact_token"]
    counts = record["counts"]
    try:
        result = await services.projects.project_remove(project['id'], node_id, expected_impact)
    except WriteUnconfirmed as exc:
        raise unconfirmed('PROJECT_REMOVE_UNCONFIRMED', 'deletion') from exc
    except StorageError as exc:
        raise failure(exc) from exc
    if (not isinstance(result, dict) or result.get("id") != removed_id or result.get("deleted") is not True
            or result.get("impact_token") != expected_impact
            or any(type(result.get(key)) is not int or result[key] != counts[key]
                   for key in ("affected_folders", "affected_references"))):
        raise unconfirmed('PROJECT_REMOVE_UNCONFIRMED', 'deletion')
    path = result.get("path")
    if node_id is None:
        valid = path == "/"
    else:
        name = record["path"].rsplit("/", 1)[-1]
        valid = valid_receipt_path(path, name)
    if not valid:
        raise unconfirmed("PROJECT_REMOVE_UNCONFIRMED", "deletion")
    return {"status": "removed", "project_name": project["name"], "path": path,
            "affected_folders": result["affected_folders"], "affected_references": result["affected_references"]}


async def project_impact(ctx: Context, services, *, project_name, path):
    require_library(services)
    project = await project_record(services, project_name)
    result = await impact(services, project, path)
    node_id = result.pop("node_id", None)
    if path != "/":
        try:
            canonical_id(node_id)
        except ToolError:
            raise unexpected_output("deletion target") from None
    elif node_id is not None:
        raise unexpected_output("project root")
    token = result.pop('impact_token', None)
    if (not isinstance(token, str) or not token
            or any(type(result.get(key)) is not int or result[key] < 0
                   for key in ('affected_folders', 'affected_references'))):
        raise unexpected_output('project deletion impact')
    code = await preview(ctx, 'project-deletion',
                         {'project_id': project['id'], 'path': path}, impact_token=token, node_id=node_id,
                         counts={k: result[k] for k in ("affected_folders", "affected_references")})
    return {**result, 'confirmation': code}


async def _confirmed(ctx, services, *, project_name, confirmation, confirmed, path):
    require_library(services)
    project = await project_record(services, project_name)
    if not confirmation:
        raise confirmation_required('inspect project impact first')
    if not confirmed:
        raise user_confirmation_required()
    record = await confirm(ctx, 'project-deletion', 'inspect project impact', confirmation, confirmed,
                           {'project_id': project['id'], 'path': path},
                           expired_action='inspect impact and obtain approval')
    return project, record


async def delete_project(ctx: Context, services, *, project_name, confirmation, confirmed):
    project, record = await _confirmed(ctx, services, project_name=project_name, confirmation=confirmation,
                                              confirmed=confirmed, path='/')
    return await remove(services, project, record)


async def remove_node(ctx: Context, services, *, project_name, path, confirmation, confirmed):
    if path == '/':
        raise ToolError('INVALID_PATH: use project_delete to remove the project')
    project, record = await _confirmed(ctx, services, project_name=project_name, confirmation=confirmation,
                                              confirmed=confirmed, path=path)
    return await remove(services, project, record)
