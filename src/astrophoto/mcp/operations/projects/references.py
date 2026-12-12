"""Project asset references."""

from fastmcp.exceptions import ToolError

from ....core.errors import StorageError, WriteUnconfirmed
from ...api.errors import canonical_id
from ...api.projects.views import logical_path, node_view
from ...protocol.binding import target_binding
from ...protocol.naming import key
from ...protocol.payloads import compact
from . import failure, unconfirmed, unexpected_output
from .tree import project_record


async def add_assets(services, *, project_name, folder_path, assets):
    target = await target_binding(services)
    project = await project_record(services, project_name, target[1])
    folder_path = logical_path(folder_path)
    entries = [compact(resource_name=item.name, name=item.alias) for item in assets]
    try:
        result = await services.projects.project_add_references(
            target[1], project['id'], {'parent_path': folder_path, 'assets': entries})
        rows = result.get('items') if isinstance(result, dict) else None
        if not isinstance(rows, list) or len(rows) != len(entries):
            raise unexpected_output('project reference receipt')
        items = []
        for row, requested in zip(rows, assets):
            item = node_view(row, folder_path)
            if (row.get('project_id') != project['id'] or not isinstance(row.get('resource_id'), str)
                    or (folder_path == '/') != (row.get('parent_id') is None)
                    or row.get('parent_id') != rows[0].get('parent_id')
                    or key(row['resource_name']) != key(requested.name)
                    or key(row['name']) != key(requested.alias or requested.name)):
                raise unexpected_output('project reference')
            try:
                canonical_id(row['resource_id'])
            except ToolError:
                raise unexpected_output('project resource identifier') from None
            items.append(item)
    except WriteUnconfirmed as exc:
        raise unconfirmed('PROJECT_REFERENCES_UNCONFIRMED', 'additions') from exc
    except StorageError as exc:
        raise failure(exc) from exc
    except ToolError as exc:
        raise unconfirmed('PROJECT_REFERENCES_UNCONFIRMED', 'additions') from exc
    return {'project_name': project['name'], 'items': items}
